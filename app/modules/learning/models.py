from django.conf import settings
from django.db import models
from django.db.models import Q


class ReviewGrant(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    teaching_assignment=models.ForeignKey('academics.TeachingAssignment',on_delete=models.PROTECT)
    is_active=models.BooleanField(default=True)
    granted_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','teaching_assignment'],name='learning_review_grant_unique')]
        verbose_name='mandat peninjauan Kurikulum'
        verbose_name_plural='mandat peninjauan Kurikulum'


class LearningPlan(models.Model):
    teaching_assignment=models.OneToOneField('academics.TeachingAssignment',on_delete=models.PROTECT,related_name='learning_plan')
    title=models.CharField(max_length=200)
    status=models.CharField(max_length=12,choices=[('draft','Draf'),('published','Diterbitkan')],default='draft')
    revision=models.PositiveIntegerField(default=1)
    updated_at=models.DateTimeField(auto_now=True)

    class Meta:
        constraints=[models.CheckConstraint(condition=Q(status__in=['draft','published']),name='learning_plan_status'),
            models.CheckConstraint(condition=Q(revision__gt=0),name='learning_plan_revision_positive')]


class Topic(models.Model):
    plan=models.ForeignKey(LearningPlan,on_delete=models.PROTECT,related_name='topics')
    position=models.PositiveIntegerField()
    week_number=models.PositiveIntegerField(null=True,blank=True)
    title=models.CharField(max_length=200)
    objectives=models.TextField(max_length=5000)
    activities=models.TextField(max_length=10000)

    class Meta:
        ordering=['position','pk']
        constraints=[models.UniqueConstraint(fields=['plan','position'],name='learning_topic_order',deferrable=models.Deferrable.DEFERRED),
            models.CheckConstraint(condition=Q(position__gt=0),name='learning_topic_position_positive'),
            models.CheckConstraint(condition=Q(week_number__isnull=True)|Q(week_number__gt=0),name='learning_topic_week_positive')]


class TopicMaterial(models.Model):
    topic=models.ForeignKey(Topic,on_delete=models.PROTECT,related_name='material_links')
    material=models.ForeignKey('materials.Material',on_delete=models.PROTECT)
    class Meta: constraints=[models.UniqueConstraint(fields=['topic','material'],name='learning_topic_material_unique')]


class TopicTask(models.Model):
    topic=models.ForeignKey(Topic,on_delete=models.PROTECT,related_name='task_links')
    task=models.ForeignKey('assignments.Task',on_delete=models.PROTECT)
    class Meta: constraints=[models.UniqueConstraint(fields=['topic','task'],name='learning_topic_task_unique')]


class PlanChange(models.Model):
    plan=models.ForeignKey(LearningPlan,on_delete=models.PROTECT,related_name='history')
    number=models.PositiveIntegerField()
    token=models.UUIDField(unique=True)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    reason=models.CharField(max_length=200)
    action=models.CharField(max_length=16)
    snapshot=models.JSONField()
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=['-number']
        constraints=[models.UniqueConstraint(fields=['plan','number'],name='learning_plan_change_unique')]
