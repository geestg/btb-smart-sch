from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied,ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404,render,redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from modules.materials.access import visible_materials,teaching_assignments
from modules.assignments.access import visible_tasks
from modules.materials.uploads import upload_issue
from modules.accounts.roles import role_names
from .access import require_role,rooms,can_manage,can_review,student_assignments
from .models import LearningPlan,Topic
from .forms import Filters,ActionForm,PlanForm,TopicForm
from .services import change,Conflict,SaveFailure
from . import reports


def workspace(request):
    require_role(request.user)
    modes=[{'key':key,'label':label}for key,label in [('teacher','Mengajar'),('curriculum','Peninjauan Kurikulum'),('student','Pembelajaran saya')] if key in role_names(request.user)]
    mode=request.GET.get('mode',modes[0]['key'])
    if mode not in {item['key'] for item in modes}:raise PermissionDenied
    return {'learning_mode':mode,'learning_modes':modes}


def scoped_room(request,pk):
    return get_object_or_404(rooms(request.user,workspace(request)['learning_mode']),pk=pk)


@never_cache
@login_required
@require_http_methods(['GET','HEAD'])
def index(request):
    context=workspace(request);mode=context['learning_mode']
    scope=rooms(request.user,mode);form=Filters(request.GET,scope=scope);query=scope
    if form.is_valid():
        for field in ['class_group','subject','semester']:
            if form.cleaned_data[field]:query=query.filter(**{field:form.cleaned_data[field]})
        if form.cleaned_data['academic_year']:query=query.filter(class_group__academic_year=form.cleaned_data['academic_year'])
        if form.cleaned_data['coverage']=='published':query=query.filter(learning_plan__status='published')
        elif form.cleaned_data['coverage']=='missing':query=query.exclude(learning_plan__status='published')
    else:query=query.none()
    params=request.GET.copy();params.pop('page',None)
    primary=['semester','class_group'] if mode=='curriculum' else ['semester','class_group','subject']
    extra=['subject','academic_year','coverage'] if mode=='curriculum' else ['academic_year','coverage']
    if mode=='student':
        primary=[name for name in ['semester','class_group','subject'] if form.fields[name].queryset.count()>1]
        extra=[]
        assignments=student_assignments(request.user)
        context['student_classes']=list(assignments.order_by('class_group__name').values_list('class_group__name',flat=True).distinct())
        context['student_periods']=list(assignments.order_by('semester__name').values_list('semester__name','class_group__academic_year__name').distinct())
    page=Paginator(query,12).get_page(request.GET.get('page'))
    manageable=set(teaching_assignments(request.user).values_list('pk',flat=True))
    for item in page:item.may_manage=mode=='teacher' and item.pk in manageable
    return render(request,'learning/index.html',{**context,'form':form,'page_obj':page,'filter_query':params.urlencode(),
        'primary_filters':[form[name] for name in primary],'extra_filters':[form[name] for name in extra],
        'more_filters_open':any(form[name].value() or form[name].errors for name in extra)})


@never_cache
@login_required
@require_http_methods(['GET','HEAD'])
def room(request,pk):
    course=scoped_room(request,pk);plan=LearningPlan.objects.filter(teaching_assignment=course).first()
    context=workspace(request);mode=context['learning_mode']
    manager=mode=='teacher' and can_manage(request.user,course);reviewer=mode=='curriculum' and can_review(request.user,course)
    topics=Paginator(plan.topics.all() if plan else Topic.objects.none(),12).get_page(request.GET.get('page'))
    material_ids=set(visible_materials(request.user).filter(teaching_assignment=course).values_list('pk',flat=True))
    task_ids=set(visible_tasks(request.user).filter(teaching_assignment=course).values_list('pk',flat=True))
    if mode=='student':
        material_ids=set(visible_materials(request.user).filter(teaching_assignment=course,status='published').values_list('pk',flat=True))
        task_ids=set(visible_tasks(request.user).filter(teaching_assignment=course,status__in=['published','archived']).values_list('pk',flat=True))
    own_submissions={s.task_id:s for s in reports.submissions(reports.relevant_tasks(course),[request.user.pk])} if mode=='student' else {}
    for topic in topics:
        topic.sources=[]
        for link in topic.material_links.select_related('material').all():
            allowed=mode!='curriculum' and link.material_id in material_ids
            title=link.material.title if allowed else f'{link.material.title} · {link.material.get_status_display()} (peninjauan)' if reviewer and link.material.teaching_assignment_id==course.pk else 'Materi belum tersedia'
            topic.sources.append({'kind':'material','id':link.material_id,'title':title,'allowed':allowed})
        for link in topic.task_links.select_related('task').all():
            allowed=mode!='curriculum' and link.task_id in task_ids
            title=link.task.title if allowed else f'{link.task.title} · {link.task.get_status_display()} (peninjauan)' if reviewer and link.task.teaching_assignment_id==course.pk else 'Tugas belum tersedia'
            topic.sources.append({'kind':'task','id':link.task_id,'title':title,'allowed':allowed,
                'state':reports.row(link.task,own_submissions.get(link.task_id))['state'] if mode=='student' and allowed else ''})
        topic.source_groups=[{'label':label,'items':[s for s in topic.sources if s['kind']==kind and (mode!='student' or s['allowed'])]}
            for kind,label in [('material','Materi'),('task','Tugas')]]
        topic.material_count=sum(s['kind']=='material' and (s['allowed'] or reviewer) for s in topic.sources)
        topic.task_count=sum(s['kind']=='task' and (s['allowed'] or reviewer) for s in topic.sources)
    return render(request,'learning/room.html',{**context,'room':course,'plan':plan,'page_obj':topics,'manager':manager,'reviewer':reviewer,'filter_query':'mode='+mode})


LABELS={'create':'Buat rencana','title':'Ubah judul rencana','topic':'Simpan topik','publish':'Terbitkan rencana','draft':'Kembalikan rencana ke draf','up':'Naikkan topik','down':'Turunkan topik'}


@never_cache
@login_required
@require_http_methods(['GET','POST'])
def edit(request,pk,kind,topic_pk=None):
    course=scoped_room(request,pk)
    context=workspace(request)
    if context['learning_mode']!='teacher' or not can_manage(request.user,course):raise PermissionDenied
    if kind not in LABELS:
        from django.http import Http404
        raise Http404
    plan=LearningPlan.objects.filter(teaching_assignment=course).first()
    topic=get_object_or_404(Topic,pk=topic_pk,plan=plan) if topic_pk else None
    form_class=TopicForm if kind=='topic' else PlanForm if kind in ['create','title'] else ActionForm
    form=form_class(request.POST if request.method=='POST' else None,initial={'revision':plan.revision if plan else None,**({'title':plan.title if plan else ''} if form_class==PlanForm else {})},
        **({'room':course,'topic':topic} if kind=='topic' else {}))
    if kind!='create':form.fields['revision'].required=True
    status=200
    if request.method=='POST' and (request.FILES or upload_issue(request)):form.add_error(None,'Formulir ini tidak menerima unggahan. Tautkan berkas melalui Materi atau Tugas.')
    if request.method=='POST' and form.is_valid():
        try:change(request.user,pk,kind,form.cleaned_data,topic_pk)
        except (Conflict,SaveFailure,ValidationError) as exc:
            form.add_error(None,' '.join(exc.messages) if isinstance(exc,ValidationError) else str(exc))
            status=409 if isinstance(exc,Conflict) else 503 if isinstance(exc,SaveFailure) else 200
        else:
            messages.success(request,'Perubahan rencana tersimpan. Tautan dan rekap tetap mengikuti data sumber.')
            return redirect(reverse('learning:room',kwargs={'pk':pk})+'?mode=teacher')
    return render(request,'learning/form.html',{**context,'room':course,'form':form,'heading':LABELS[kind],'action':kind},status=status)


@never_cache
@login_required
@require_http_methods(['GET','HEAD'])
def report(request,pk):
    course=scoped_room(request,pk);context=workspace(request);mode=context['learning_mode']
    staff=(mode=='teacher' and can_manage(request.user,course)) or (mode=='curriculum' and can_review(request.user,course))
    tasks=list(reports.relevant_tasks(course));task_map={t.pk:t for t in tasks}
    rows=[]
    if staff:
        page=Paginator(reports.enrollment_pairs(course,tasks),25).get_page(request.GET.get('page'))
        student_ids={r['student__user_id'] for r in page}
        submissions={(s.student_id,s.task_id):s for s in reports.submissions(tasks,student_ids)}
        for item in page:
            name=(' '.join([item['student__user__first_name'],item['student__user__last_name']])).strip() or item['student__user__username']
            rows.append(reports.row(task_map[item['task_id']],submissions.get((item['student__user_id'],item['task_id'])),name))
        collected=reports.submissions(tasks,reports.students(course).values('student__user_id')).filter(confirmed=True).count()
        assigned=reports.students(course).count()*len(tasks)
    else:
        page=Paginator(tasks,25).get_page(request.GET.get('page'))
        own={s.task_id:s for s in reports.submissions(tasks,[request.user.pk],include_comments=True)}
        rows=[reports.row(task,own.get(task.pk))for task in page]
        collected=sum(s.confirmed for s in own.values());assigned=len(tasks)
    return render(request,'learning/report.html',{**context,'room':course,'rows':rows,'page_obj':page,'staff':staff,'teacher':mode=='teacher' and can_manage(request.user,course),
        'filter_query':'mode='+mode,
        'definition':reports.DEFINITION,'collected':collected,'assigned':assigned,'task_count':len(tasks)})


@never_cache
@login_required
@require_http_methods(['GET','HEAD'])
def history(request,pk):
    course=scoped_room(request,pk)
    context=workspace(request)
    if context['learning_mode']!='teacher' or not can_manage(request.user,course):raise PermissionDenied
    plan=get_object_or_404(LearningPlan,teaching_assignment=course)
    page=Paginator(plan.history.select_related('actor'),15).get_page(request.GET.get('page'))
    material_ids={pk for item in page for topic in item.snapshot['topics'] for pk in topic['materials']}
    task_ids={pk for item in page for topic in item.snapshot['topics'] for pk in topic['tasks']}
    titles={
        'materials':dict(visible_materials(request.user).filter(teaching_assignment=course,pk__in=material_ids).values_list('pk','title')),
        'tasks':dict(visible_tasks(request.user).filter(teaching_assignment=course,pk__in=task_ids).values_list('pk','title'))}
    for item in page:
        item.action_label=LABELS.get(item.action,item.action)
        item.status_label='Diterbitkan' if item.snapshot['status']=='published' else 'Draf'
        item.detail_topics=[]
        for topic in item.snapshot['topics']:
            groups=[{'label':label,'items':[{'id':pk,'title':titles[key].get(pk,f'{label} #{pk} · tidak tersedia untuk akun ini')}
                for pk in topic[key]]}for key,label in [('materials','Materi'),('tasks','Tugas')]]
            item.detail_topics.append({**topic,'source_groups':groups})
    return render(request,'learning/history.html',{**context,'room':course,'page_obj':page,'filter_query':'mode=teacher'})
