from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from modules.accounts.admin import ReasonedAdminMixin
from modules.accounts.forms import ReasonForm
from .models import ReviewGrant


class GrantForm(ReasonForm):
    def clean(self):
        data=super().clean()
        if self.instance.pk:
            old=ReviewGrant.objects.get(pk=self.instance.pk)
            if old.user!=data.get('user') or old.teaching_assignment!=data.get('teaching_assignment'):
                raise ValidationError('Identitas mandat tidak ditukar. Akhiri mandat lama lalu tetapkan yang baru.')
        return data


@admin.register(ReviewGrant)
class ReviewGrantAdmin(ReasonedAdminMixin,admin.ModelAdmin):
    form=GrantForm
    list_display=['user','teaching_assignment','is_active','granted_by','created_at']
    readonly_fields=['granted_by','created_at']
    def has_module_permission(self,request):return request.user.is_active and request.user.is_superuser
    def has_view_permission(self,request,obj=None):return self.has_module_permission(request)
    def has_change_permission(self,request,obj=None):return self.has_module_permission(request)
    def has_add_permission(self,request):return self.has_module_permission(request)
    def has_delete_permission(self,request,obj=None):return False
    def formfield_for_foreignkey(self,db_field,request,**kwargs):
        if db_field.name=='user':kwargs['queryset']=get_user_model().objects.filter(is_active=True,groups__name='curriculum').distinct()
        return super().formfield_for_foreignkey(db_field,request,**kwargs)
    def save_model(self,request,obj,form,change):
        if not change:obj.granted_by=request.user
        super().save_model(request,obj,form,change)
