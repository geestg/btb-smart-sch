from django.urls import path
from . import views

app_name='learning'
urlpatterns=[path('',views.index,name='index'),path('ruang/<int:pk>/',views.room,name='room'),
    path('ruang/<int:pk>/rekap/',views.report,name='report'),path('ruang/<int:pk>/riwayat/',views.history,name='history'),
    path('ruang/<int:pk>/tindakan/<slug:kind>/',views.edit,name='edit'),
    path('ruang/<int:pk>/topik/<int:topic_pk>/<slug:kind>/',views.edit,name='topic_edit')]
