"""BK family and correspondence endpoints; every object is scoped on the server."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from modules.accounts.models import GuardianLink
from . import family, correspondence as letters
from .access import require, scoped_students, visible_incidents, mandates, allowed
from .forms import ActionForm, GuardianLinkForm, GuardianPublicationForm, LetterForm, ReviewForm
from .models import FollowUpReview, LetterDelivery
from .services import Conflict, SaveFailure
from .views import context, failure


def parent_home(request,entry_pk=None):
    from django.core.exceptions import PermissionDenied
    from modules.accounts.roles import role_names
    from modules.academics.models import Enrollment
    if 'guardian' not in role_names(request.user): raise PermissionDenied
    student=family.linked_student(request.user)
    entries=family.guardian_entries(request.user,student) if student else None
    entry=get_object_or_404(entries,pk=entry_pk) if entry_pk and student else None
    if entry_pk and not student: raise Http404
    deliveries=letters.guardian_deliveries(request.user).filter(letter__status='authorized',letter__delivery_state='sent')
    return page(request,'family_book',student=student,entries=entries,entry=entry,deliveries=deliveries,
        class_names=Enrollment.objects.filter(student=student,is_active=True).values_list('class_group__name',flat=True) if student else [],
        family_total=(entries.aggregate(total=Sum('points'))['total'] or 0) if student else None)


def page(request, template, **kwargs):
    return render(request, 'counseling/'+template+'.html', context(request, **kwargs))


def form_page(request, form, heading, button, back, status=200, **extra):
    return render(request,'counseling/form.html',context(request,form=form,heading=heading,button=button,return_url=back,
        helper_title='Akses dan jejak BK',helper_text='Relasi keluarga harus diverifikasi. Ringkasan Orang Tua disetujui terpisah; bukti internal dan konseling tidak ikut diterbitkan. Surat masih CONTOH sampai format dan kewenangan nyata disahkan sekolah.',**extra),status=status)


def no_files(request,form):
    if request.method=='POST' and request.FILES:
        form.add_error(None,'Formulir ini tidak menerima unggahan.')


@never_cache
@login_required
@require_http_methods(['GET','HEAD'])
def links(request):
    if not mandates(request.user,'guardians').exists():
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    query=GuardianLink.objects.filter(student__in=scoped_students(request.user,'guardians')).select_related('student__user','guardian','verified_by')
    return page(request,'links',links=query)


@never_cache
@login_required
@require_http_methods(['GET','POST'])
def link_edit(request,pk=None,revoke=False):
    link=get_object_or_404(GuardianLink.objects.filter(student__in=scoped_students(request.user,'guardians')),pk=pk) if pk else None
    if not mandates(request.user,'guardians').exists():
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form=ActionForm(request.POST or None,initial={'revision':1}) if revoke else GuardianLinkForm(request.POST or None,user=request.user,link=link)
    no_files(request,form); status=200
    if request.method=='POST' and form.is_valid():
        try:
            family.revoke_link(request.user,pk,form.cleaned_data) if revoke else family.save_link(request.user,form.cleaned_data,pk)
        except (Conflict,SaveFailure,ValidationError) as exc: status=failure(form,exc)
        else:
            messages.success(request,'Relasi dicabut; akses ditutup segera.' if revoke else 'Hubungan dan penetapan penerima tercatat beserta pemeriksanya.')
            return redirect('counseling:links')
    return form_page(request,form,'Cabut relasi Orang Tua' if revoke else 'Verifikasi relasi Orang Tua','Cabut relasi' if revoke else 'Simpan verifikasi',reverse('counseling:links'),status)


@never_cache
@login_required
@require_http_methods(['GET','POST'])
def publish(request,pk,withdraw=False):
    case=get_object_or_404(visible_incidents(request.user),pk=pk); require(request.user,'publish',case.student)
    form=(ActionForm if withdraw else GuardianPublicationForm)(request.POST or None,initial={'revision':case.revision})
    no_files(request,form); status=200
    if request.method=='POST' and form.is_valid():
        try: family.publish_guardian(request.user,pk,form.cleaned_data,withdraw=withdraw)
        except (Conflict,SaveFailure,ValidationError) as exc: status=failure(form,exc)
        else:
            messages.success(request,'Publikasi Orang Tua ditarik beserta surat yang memakai dasar ini.' if withdraw else 'Ringkasan disetujui untuk Orang Tua yang memiliki relasi sah.')
            return redirect('counseling:case',pk=pk)
    return form_page(request,form,'Tarik ringkasan Orang Tua' if withdraw else 'Setujui ringkasan khusus Orang Tua','Tarik publikasi' if withdraw else 'Setujui publikasi Orang Tua',reverse('counseling:case',args=[pk]),status,incident=case)


@never_cache
@login_required
@require_http_methods(['GET','HEAD'])
def children(request,pk=None,entry_pk=None):
    # Compatibility URLs cannot choose or change the linked student.
    if pk and not family.children(request.user).filter(pk=pk).exists(): raise Http404
    if entry_pk: return parent_home(request,entry_pk=entry_pk)
    return redirect('counseling:index')


@never_cache
@login_required
@require_http_methods(['GET','HEAD','POST'])
def inbox(request,pk=None,read=False,download=False):
    delivery=None
    if pk:
        try: delivery=letters.guardian_letter(request.user,pk)
        except LetterDelivery.DoesNotExist: raise Http404
        if read:
            if request.method!='POST': return HttpResponse(status=405)
            letters.mark_read(request.user,pk)
            return redirect('counseling:inbox_detail',pk=pk)
        if request.method=='POST': return HttpResponse(status=405)
        if download: return private_pdf(request,delivery.letter)
    elif request.method=='POST': return HttpResponse(status=405)
    query=letters.guardian_deliveries(request.user).filter(letter__status='authorized',letter__delivery_state='sent')
    return page(request,'inbox',deliveries=query,delivery=delivery)


def private_pdf(request,letter):
    if not letter.attachment_id: raise Http404
    try: stream=letter.attachment.file.open('rb')
    except OSError:
        return render(request,'status.html',{'code':'503','title':'Surat belum dapat diunduh','explanation':'Coba lagi setelah penyimpanan pulih; nomor surat tetap tersimpan.'},status=503)
    response=FileResponse(stream,as_attachment=True,filename=letter.attachment.original_name,content_type='application/pdf')
    response['Content-Security-Policy']="sandbox; default-src 'none'"
    return response


@never_cache
@login_required
@require_http_methods(['GET','HEAD'])
def letter_list(request):
    if not (mandates(request.user,'letters').exists() or mandates(request.user,'sign_letter').exists()):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    return page(request,'letters',letters=letters.visible_letters(request.user))


@never_cache
@login_required
@require_http_methods(['GET','HEAD','POST'])
def letter(request,pk,kind='detail'):
    item=get_object_or_404(letters.visible_letters(request.user),pk=pk)
    student=item.stage.student
    if kind in ['detail','pdf','preview']:
        if request.method=='POST': return HttpResponse(status=405)
        if kind=='pdf': return private_pdf(request,item)
        if kind=='preview':
            from .letter_pdf import render_letter
            response=HttpResponse(render_letter(item),content_type='application/pdf')
            response['Content-Disposition']='attachment; filename="pratinjau-contoh.pdf"'
            response['Content-Security-Policy']="sandbox; default-src 'none'"
            return response
        current,pubs,_=letters.approval_basis(student)
        return page(request,'letter',letter=item,can_edit=allowed(request.user,'letters',student),can_sign=allowed(request.user,'sign_letter',student),
            basis_count=len(current),published_count=len(pubs),events=item.events.select_related('actor'),versions=item.stage.versions.all())
    cap='sign_letter' if kind in ['authorize','withdraw','reissue'] else 'letters'
    if kind=='retry' and allowed(request.user,'sign_letter',student): cap='sign_letter'
    require(request.user,cap,student)
    titles={'edit':'Lengkapi draf surat','authorize':'Sahkan surat CONTOH dan kirim otomatis','retry':'Coba proses PDF/pengiriman lagi','withdraw':'Tarik surat','reissue':'Tarik dan siapkan versi pengganti','review':'Minta peninjauan dasar surat'}
    if kind not in titles: raise Http404
    form=LetterForm(request.POST or None,letter=item,authorize=kind=='authorize') if kind in ['edit','authorize'] else ActionForm(request.POST or None,initial={'revision':item.revision})
    no_files(request,form); status=200
    if request.method=='POST' and form.is_valid():
        try:
            if kind in ['edit','authorize']: result=letters.save_letter(request.user,pk,form.cleaned_data,authorize=kind=='authorize')
            elif kind=='retry': result=letters.process_letter(request.user,pk)
            elif kind=='review':
                review=letters.refresh_review(request.user,pk,form.cleaned_data)
                return redirect('counseling:review',pk=review.pk)
            else: result=letters.withdraw_letter(request.user,pk,form.cleaned_data,reissue=kind=='reissue')
        except (Conflict,SaveFailure,ValidationError) as exc: status=failure(form,exc)
        else:
            messages.success(request,'Tindakan tercatat. Periksa status PDF dan tujuan pengiriman di detail surat.')
            return redirect('counseling:letter',pk=result.pk)
    return form_page(request,form,titles[kind],titles[kind],reverse('counseling:letter',args=[pk]),status)


@never_cache
@login_required
@require_http_methods(['GET','HEAD','POST'])
def reviews(request,pk=None):
    scope=scoped_students(request.user,'decide')|scoped_students(request.user,'letters')|scoped_students(request.user,'sign_letter')
    if not scope.exists():
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    query=FollowUpReview.objects.filter(student__in=scope).select_related('student__user','resolved_by').order_by('-pk')
    if not pk:
        if request.method=='POST': return HttpResponse(status=405)
        return page(request,'reviews',reviews=query)
    review=get_object_or_404(query,pk=pk)
    can_decide=allowed(request.user,'decide',review.student)
    form=ReviewForm(request.POST or None); status=200
    if request.method=='POST':
        require(request.user,'decide',review.student); no_files(request,form)
        if form.is_valid():
            try: letters.resolve_review(request.user,pk,form.cleaned_data)
            except (Conflict,SaveFailure,ValidationError) as exc: status=failure(form,exc)
            else: return redirect('counseling:review',pk=pk)
    return render(request,'counseling/review.html',context(request,review=review,form=form,can_decide=can_decide,
        is_stale=review.fingerprint!=letters.fingerprint(review.student)),status=status)
