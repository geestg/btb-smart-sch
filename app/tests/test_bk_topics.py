from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from modules.counseling.models import RegulationTopic
from modules.counseling.topics import clean, lists
from modules.counseling.source import SOURCE_SHA
from tests.test_counseling import setup_data


@override_settings(ALLOWED_HOSTS=['testserver'])
class TopicTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_data(cls)
        cls.version.source_sha256=SOURCE_SHA; cls.version.save()
        cls.row=dict(slug='hp',code='B.13',title='Pemakaian HP',position=1,source_pages=[13],search_text='Pemeriksaan HP dijaga kerahasiaannya.',content_sha256='c'*64,
            blocks=[{'kind':'item','id':'hp-7','label':'7','text':'Pemeriksaan HP dijaga kerahasiaannya.','pages':[13],'children':[]}])
        RegulationTopic.objects.create(version=cls.version,**cls.row)

    def test_index_is_short_search_has_snippet_and_clause_anchor(self):
        self.client.force_login(self.student)
        response=self.client.get('/bk/tata-tertib/')
        self.assertContains(response,'Pemakaian HP')
        self.assertNotContains(response,'Pemeriksaan HP dijaga')
        self.assertContains(self.client.get('/bk/tata-tertib/?q=kerahasiaannya'),'/bk/tata-tertib/hp/#hp-7')
        self.assertContains(self.client.get('/bk/tata-tertib/hp/'),'value="7"')

    def test_source_pages_and_nested_numbering_preserved_not_raw_preformatted_text(self):
        blocks=lists([{'kind':'item','label':'4','text':'Sumber dimulai empat','children':[{'kind':'item','label':'a','text':'Anak','children':[]}]}])
        self.assertEqual(blocks[0]['children'][0]['value'],4)
        self.assertEqual(blocks[0]['children'][0]['children'][0]['mode'],'letter')
        self.assertEqual(clean('rambu-ram\n bu'),'rambu-rambu')
        self.client.force_login(self.student)
        self.assertContains(self.client.get('/bk/tata-tertib/hp/'),'halaman PDF 13')
        self.assertNotContains(self.client.get('/bk/tata-tertib/hp/'),'source-text')

    def test_reading_edition_seed_is_idempotent_and_refuses_overwrite(self):
        with patch('modules.counseling.management.commands.prepare_regulation_topics.build_topics',return_value=[self.row]):
            call_command('prepare_regulation_topics',pdf='source',text='reviewed',stdout=StringIO())
            call_command('prepare_regulation_topics',pdf='source',text='reviewed',stdout=StringIO())
        changed={**self.row,'search_text':'berbeda'}
        with patch('modules.counseling.management.commands.prepare_regulation_topics.build_topics',return_value=[changed]):
            with self.assertRaises(CommandError): call_command('prepare_regulation_topics',pdf='source',text='reviewed',stdout=StringIO())
        self.assertEqual(RegulationTopic.objects.count(),1)

    def test_unlinked_guardian_and_anonymous_cannot_read_internal_document(self):
        self.assertEqual(self.client.get('/bk/tata-tertib/hp/').status_code,302)
        self.client.force_login(self.guardian)
        self.assertEqual(self.client.get('/bk/tata-tertib/hp/').status_code,403)
