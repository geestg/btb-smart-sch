from contextlib import contextmanager
from django.core.exceptions import ValidationError
from django.db import transaction,DatabaseError
from modules.academics.models import TeachingAssignment
from modules.materials.access import require_management
from modules.materials.models import Material
from modules.assignments.models import Task
from modules.materials.services import MaterialConflict as Conflict,SaveFailure
from .models import LearningPlan,Topic,TopicMaterial,TopicTask,PlanChange


@contextmanager
def atomic_plan():
    try:
        with transaction.atomic():yield
    except DatabaseError as exc:raise SaveFailure('Perubahan belum tersimpan. Muat ulang dan coba setelah koneksi pulih.') from exc


def snapshot(plan):
    return {'title':plan.title,'status':plan.status,'topics':[{'id':t.pk,'position':t.position,'week_number':t.week_number,'title':t.title,
        'objectives':t.objectives,'activities':t.activities,'materials':list(t.material_links.order_by('material_id').values_list('material_id',flat=True)),
        'tasks':list(t.task_links.order_by('task_id').values_list('task_id',flat=True))}for t in plan.topics.all()]}


def validate_links(room,materials,tasks,published=False):
    for model,ids,label in [(Material,materials,'Materi'),(Task,tasks,'Tugas')]:
        ids=set(ids)
        query=model.objects.filter(pk__in=ids,teaching_assignment=room,teaching_assignment__is_active=True)
        if published:query=query.filter(status='published')
        if query.count()!=len(ids):raise ValidationError(f'{label} harus dari penugasan ini, dengan kelas/mapel/semester yang sama'+(' dan sudah diterbitkan.' if published else '.'))


def change(actor,assignment_id,kind,data,topic_id=None):
    with atomic_plan():
        room=TeachingAssignment.objects.select_for_update().get(pk=assignment_id)
        require_management(actor,room)
        previous=PlanChange.objects.filter(token=data['token']).select_related('plan').first()
        if previous:
            if previous.actor_id!=actor.pk or previous.plan.teaching_assignment_id!=room.pk or previous.action!=kind or previous.snapshot.get('request_topic_id')!=topic_id:raise Conflict('Identitas tindakan berbeda. Muat ulang formulir.')
            return previous.plan
        plan=LearningPlan.objects.select_for_update().filter(teaching_assignment=room).first()
        if kind=='create':
            if plan:raise Conflict('Rencana sudah tersedia. Buka ruang pembelajaran untuk melanjutkan.')
            plan=LearningPlan(teaching_assignment=room,title=data['title']);plan.full_clean();plan.save()
        else:
            if not plan or plan.revision!=data['revision']:raise Conflict('Rencana berubah sejak formulir dibuka. Muat ulang sebelum menyimpan.')
            if kind not in ['draft'] and plan.status!='draft':raise Conflict('Kembalikan rencana ke draf sebelum mengubah atau menerbitkannya.')
            if kind=='title':plan.title=data['title']
            elif kind=='topic':
                material_ids=[m.pk for m in data['materials']];task_ids=[t.pk for t in data['tasks']]
                validate_links(room,material_ids,task_ids)
                topic=plan.topics.get(pk=topic_id) if topic_id else Topic(plan=plan,position=plan.topics.count()+1)
                for field in ['title','week_number','objectives','activities']:setattr(topic,field,data[field])
                topic.full_clean();topic.save()
                topic.material_links.exclude(material_id__in=material_ids).delete()
                topic.task_links.exclude(task_id__in=task_ids).delete()
                for pk in set(material_ids):TopicMaterial.objects.get_or_create(topic=topic,material_id=pk)
                for pk in set(task_ids):TopicTask.objects.get_or_create(topic=topic,task_id=pk)
            elif kind in ['up','down']:
                topic=plan.topics.get(pk=topic_id)
                ordered=list(plan.topics.all());index=next(i for i,t in enumerate(ordered) if t.pk==topic.pk)
                target=index+(-1 if kind=='up' else 1)
                if target<0 or target>=len(ordered):raise Conflict('Topik sudah berada di ujung urutan.')
                ordered[index],ordered[target]=ordered[target],ordered[index]
                for n,t in enumerate(ordered,1):Topic.objects.filter(pk=t.pk).update(position=n)
            elif kind=='publish':
                if not plan.topics.exists():raise ValidationError('Tambahkan setidaknya satu topik dengan tujuan dan aktivitas sebelum menerbitkan.')
                validate_links(room,TopicMaterial.objects.filter(topic__plan=plan).values_list('material_id',flat=True),TopicTask.objects.filter(topic__plan=plan).values_list('task_id',flat=True),True)
                plan.status='published'
            elif kind=='draft':plan.status='draft'
            else:raise ValidationError('Tindakan tidak dikenal.')
            plan.revision+=1;plan.full_clean();plan.save()
        PlanChange.objects.create(plan=plan,number=plan.revision,token=data['token'],actor=actor,reason=data['reason'],action=kind,snapshot={**snapshot(plan),'request_topic_id':topic_id})
        return plan
