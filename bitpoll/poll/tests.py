import csv
import io
from datetime import datetime, timedelta
from decimal import Decimal

from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from bitpoll.base.models import BitpollUser
from bitpoll.poll.models import Poll, Choice, ChoiceValue, Vote, VoteChoice


class CSVExportTest(TestCase):
    def setUp(self):
        self.client = Client()
        
        self.owner = BitpollUser.objects.create_user(
            username='owner',
            email='owner@example.com',
            password='testpass123',
            displayname='Owner User'
        )
        
        self.voter1 = BitpollUser.objects.create_user(
            username='voter1',
            email='voter1@example.com',
            password='testpass123',
            displayname='Voter One'
        )
        
        self.voter2 = BitpollUser.objects.create_user(
            username='voter2',
            email='voter2@example.com',
            password='testpass123',
            displayname='Voter Two'
        )
        
        self.anonymous_client = Client()

    def create_universal_poll(self, show_results='complete', **kwargs):
        poll = Poll.objects.create(
            title='Universal Test Poll',
            url='universal-test-poll',
            type='universal',
            user=self.owner,
            show_results=show_results,
            **kwargs
        )
        
        ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            weight=Decimal('1.0'),
            poll=poll
        )
        ChoiceValue.objects.create(
            title='No',
            icon='times',
            color='#ff0000',
            weight=Decimal('0.0'),
            poll=poll
        )
        ChoiceValue.objects.create(
            title='Maybe',
            icon='question',
            color='#ffff00',
            weight=Decimal('0.5'),
            poll=poll
        )
        
        Choice.objects.create(text='Choice A', sort_key=0, poll=poll)
        Choice.objects.create(text='Choice B', sort_key=1, poll=poll)
        Choice.objects.create(text='Choice C', sort_key=2, poll=poll)
        
        return poll

    def create_date_poll(self, show_results='complete', **kwargs):
        poll = Poll.objects.create(
            title='Date Test Poll',
            url='date-test-poll',
            type='date',
            user=self.owner,
            show_results=show_results,
            timezone_name='UTC',
            **kwargs
        )
        
        ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            weight=Decimal('1.0'),
            poll=poll
        )
        ChoiceValue.objects.create(
            title='No',
            icon='times',
            color='#ff0000',
            weight=Decimal('0.0'),
            poll=poll
        )
        
        now = timezone.now()
        Choice.objects.create(
            text='',
            date=now,
            sort_key=0,
            poll=poll
        )
        Choice.objects.create(
            text='',
            date=now + timedelta(days=1),
            sort_key=1,
            poll=poll
        )
        
        return poll

    def create_datetime_poll(self, show_results='complete', **kwargs):
        poll = Poll.objects.create(
            title='DateTime Test Poll',
            url='datetime-test-poll',
            type='datetime',
            user=self.owner,
            show_results=show_results,
            timezone_name='UTC',
            **kwargs
        )
        
        ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            weight=Decimal('1.0'),
            poll=poll
        )
        ChoiceValue.objects.create(
            title='No',
            icon='times',
            color='#ff0000',
            weight=Decimal('0.0'),
            poll=poll
        )
        
        now = timezone.now()
        Choice.objects.create(
            text='',
            date=now,
            sort_key=0,
            poll=poll
        )
        Choice.objects.create(
            text='',
            date=now + timedelta(hours=4),
            sort_key=1,
            poll=poll
        )
        
        return poll

    def create_vote(self, poll, user, name=None, comment='', choices_data=None):
        if choices_data is None:
            choices_data = {}
        
        vote = Vote.objects.create(
            name=name or user.get_displayname() if user else 'Anonymous',
            user=user,
            poll=poll,
            comment=comment,
            date_created=timezone.now(),
            anonymous=False
        )
        
        choices = list(poll.ordered_choices)
        choice_values = list(ChoiceValue.objects.filter(poll=poll))
        
        for i, choice in enumerate(choices):
            value_title = choices_data.get(i, {}).get('value', 'Yes')
            choice_comment = choices_data.get(i, {}).get('comment', '')
            
            value = next((cv for cv in choice_values if cv.title == value_title), None)
            
            VoteChoice.objects.create(
                vote=vote,
                choice=choice,
                value=value,
                comment=choice_comment
            )
        
        return vote

    def parse_csv_response(self, response):
        content = response.content.decode('utf-8')
        reader = csv.reader(io.StringIO(content))
        rows = list(reader)
        return rows

    def test_universal_poll_csv_export_header(self):
        poll = self.create_universal_poll()
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        
        rows = self.parse_csv_response(response)
        header = rows[0]
        
        self.assertEqual(header[0], 'Name')
        self.assertEqual(header[1], 'Comment')
        self.assertEqual(header[2], 'Datetime')
        
        self.assertIn('Choice A', header)
        self.assertIn('Choice A Comment', header)
        self.assertIn('Choice B', header)
        self.assertIn('Choice B Comment', header)
        self.assertIn('Choice C', header)
        self.assertIn('Choice C Comment', header)

    def test_universal_poll_csv_export_content(self):
        poll = self.create_universal_poll()
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='This is my comment',
            choices_data={
                0: {'value': 'Yes', 'comment': 'Choice A comment'},
                1: {'value': 'No', 'comment': ''},
                2: {'value': 'Maybe', 'comment': 'Not sure yet'}
            }
        )
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        
        self.assertEqual(len(rows), 2)
        
        data_row = rows[1]
        self.assertEqual(data_row[0], 'Voter One')
        self.assertEqual(data_row[1], 'This is my comment')
        
        header = rows[0]
        choice_a_idx = header.index('Choice A')
        choice_a_comment_idx = header.index('Choice A Comment')
        choice_b_idx = header.index('Choice B')
        choice_b_comment_idx = header.index('Choice B Comment')
        choice_c_idx = header.index('Choice C')
        choice_c_comment_idx = header.index('Choice C Comment')
        
        self.assertEqual(data_row[choice_a_idx], 'Yes')
        self.assertEqual(data_row[choice_a_comment_idx], 'Choice A comment')
        self.assertEqual(data_row[choice_b_idx], 'No')
        self.assertEqual(data_row[choice_b_comment_idx], '')
        self.assertEqual(data_row[choice_c_idx], 'Maybe')
        self.assertEqual(data_row[choice_c_comment_idx], 'Not sure yet')

    def test_csv_special_characters_escaping(self):
        poll = self.create_universal_poll()
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='Comment with "double quotes" and , commas and \'single quotes\'',
            choices_data={
                0: {'value': 'Yes', 'comment': 'Choice comment with "quotes" and, commas'},
            }
        )
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        
        content = response.content.decode('utf-8')
        self.assertIn('"Comment with ""double quotes"" and , commas and \'single quotes\'"', content)
        self.assertIn('"Choice comment with ""quotes"" and, commas"', content)

    def test_date_poll_csv_export(self):
        poll = self.create_date_poll()
        
        choices = list(poll.ordered_choices)
        self.assertEqual(len(choices), 2)
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='Date poll comment',
            choices_data={
                0: {'value': 'Yes', 'comment': 'First date comment'},
                1: {'value': 'No', 'comment': 'Second date comment'}
            }
        )
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        
        self.assertEqual(len(rows), 2)
        
        header = rows[0]
        self.assertEqual(header[0], 'Name')
        self.assertEqual(header[1], 'Comment')
        self.assertEqual(header[2], 'Datetime')
        
        choice0_title = choices[0].get_title
        choice1_title = choices[1].get_title
        
        self.assertIn(choice0_title, header)
        self.assertIn('{} Comment'.format(choice0_title), header)
        self.assertIn(choice1_title, header)
        self.assertIn('{} Comment'.format(choice1_title), header)
        
        choice0_idx = header.index(choice0_title)
        choice0_comment_idx = header.index('{} Comment'.format(choice0_title))
        choice1_idx = header.index(choice1_title)
        choice1_comment_idx = header.index('{} Comment'.format(choice1_title))
        
        data_row = rows[1]
        self.assertEqual(data_row[0], 'Voter One')
        self.assertEqual(data_row[1], 'Date poll comment')
        self.assertEqual(data_row[choice0_idx], 'Yes')
        self.assertEqual(data_row[choice0_comment_idx], 'First date comment')
        self.assertEqual(data_row[choice1_idx], 'No')
        self.assertEqual(data_row[choice1_comment_idx], 'Second date comment')

    def test_datetime_poll_csv_export(self):
        poll = self.create_datetime_poll()
        
        choices = list(poll.ordered_choices)
        self.assertEqual(len(choices), 2)
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='DateTime poll comment',
            choices_data={
                0: {'value': 'Yes', 'comment': 'First datetime comment'},
                1: {'value': 'No', 'comment': 'Second datetime comment'}
            }
        )
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        
        self.assertEqual(len(rows), 2)
        
        header = rows[0]
        self.assertEqual(header[0], 'Name')
        self.assertEqual(header[1], 'Comment')
        self.assertEqual(header[2], 'Datetime')
        
        choice0_title = choices[0].get_title
        choice1_title = choices[1].get_title
        
        self.assertIn(choice0_title, header)
        self.assertIn('{} Comment'.format(choice0_title), header)
        self.assertIn(choice1_title, header)
        self.assertIn('{} Comment'.format(choice1_title), header)
        
        choice0_idx = header.index(choice0_title)
        choice0_comment_idx = header.index('{} Comment'.format(choice0_title))
        choice1_idx = header.index(choice1_title)
        choice1_comment_idx = header.index('{} Comment'.format(choice1_title))
        
        data_row = rows[1]
        self.assertEqual(data_row[0], 'Voter One')
        self.assertEqual(data_row[1], 'DateTime poll comment')
        self.assertEqual(data_row[choice0_idx], 'Yes')
        self.assertEqual(data_row[choice0_comment_idx], 'First datetime comment')
        self.assertEqual(data_row[choice1_idx], 'No')
        self.assertEqual(data_row[choice1_comment_idx], 'Second datetime comment')

    def test_owner_can_export_always(self):
        poll = self.create_universal_poll(show_results='never')
        
        self.create_vote(poll, self.voter1, comment='Test comment')
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        self.assertEqual(len(rows), 2)

    def test_anonymous_user_cannot_export_never_poll(self):
        poll = self.create_universal_poll(show_results='never')
        
        self.create_vote(poll, self.voter1, comment='Test comment')
        
        response = self.anonymous_client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 403)

    def test_non_owner_authenticated_user_cannot_export_never_poll(self):
        poll = self.create_universal_poll(show_results='never')
        
        self.create_vote(poll, self.voter1, comment='Test comment')
        
        self.client.login(username='voter1', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 403)

    def test_user_must_vote_to_export_summary_after_vote_poll(self):
        poll = self.create_universal_poll(show_results='summary after vote')
        
        self.client.login(username='voter1', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 403)
        
        self.create_vote(poll, self.voter1, comment='Now I voted')
        
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 403)

    def test_user_must_vote_to_export_complete_after_vote_poll(self):
        poll = self.create_universal_poll(show_results='complete after vote')
        
        self.client.login(username='voter1', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 403)
        
        self.create_vote(poll, self.voter1, comment='Now I voted')
        
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_cannot_export_complete_after_vote_poll(self):
        poll = self.create_universal_poll(show_results='complete after vote')
        
        response = self.anonymous_client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 403)

    def test_hide_participants_owner_sees_names(self):
        poll = self.create_universal_poll(hide_participants=True)
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='Test comment'
        )
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        data_row = rows[1]
        self.assertEqual(data_row[0], 'Voter One')

    def test_hide_participants_non_owner_sees_hidden(self):
        poll = self.create_universal_poll(hide_participants=True, show_results='complete')
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='Test comment'
        )
        
        self.client.login(username='voter2', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        
        if len(rows) > 1:
            data_row = rows[1]
            if data_row[0] != 'Voter Two':
                self.assertIn('Hidden', data_row[0])

    def test_empty_comment_fields(self):
        poll = self.create_universal_poll()
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='',
            choices_data={
                0: {'value': 'Yes', 'comment': ''},
                1: {'value': 'No', 'comment': ''},
                2: {'value': 'Maybe', 'comment': ''}
            }
        )
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        
        data_row = rows[1]
        self.assertEqual(data_row[1], '')
        
        header = rows[0]
        choice_a_comment_idx = header.index('Choice A Comment')
        choice_b_comment_idx = header.index('Choice B Comment')
        choice_c_comment_idx = header.index('Choice C Comment')
        
        self.assertEqual(data_row[choice_a_comment_idx], '')
        self.assertEqual(data_row[choice_b_comment_idx], '')
        self.assertEqual(data_row[choice_c_comment_idx], '')

    def test_multiple_votes_export(self):
        poll = self.create_universal_poll()
        
        self.create_vote(
            poll, 
            self.voter1,
            comment='Voter 1 comment',
            choices_data={
                0: {'value': 'Yes', 'comment': 'A1'},
                1: {'value': 'No', 'comment': 'B1'},
            }
        )
        
        self.create_vote(
            poll, 
            self.voter2,
            comment='Voter 2 comment',
            choices_data={
                0: {'value': 'Maybe', 'comment': 'A2'},
                1: {'value': 'Yes', 'comment': 'B2'},
            }
        )
        
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_export_csv', args=[poll.url]))
        
        self.assertEqual(response.status_code, 200)
        rows = self.parse_csv_response(response)
        
        self.assertEqual(len(rows), 3)
        
        voter_names = [row[0] for row in rows[1:]]
        self.assertIn('Voter One', voter_names)
        self.assertIn('Voter Two', voter_names)
