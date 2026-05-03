from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from unittest.mock import patch, MagicMock

from bitpoll.poll.models import Poll, PollWatch, Choice, ChoiceValue


User = get_user_model()


class PollWatchTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='testuser@example.com',
            password='testpass123'
        )
        self.user2 = User.objects.create_user(
            username='testuser2',
            email='testuser2@example.com',
            password='testpass123'
        )
        self.poll = Poll.objects.create(
            title='Test Poll',
            url='test-poll',
            type='universal',
            show_results='complete'
        )
        self.watch_url = reverse('poll_watch', args=[self.poll.url])
        self.poll_url = reverse('poll', args=[self.poll.url])

    def test_watch_creates_single_record(self):
        self.client.login(username='testuser', password='testpass123')
        self.assertEqual(PollWatch.objects.count(), 0)
        response = self.client.post(self.watch_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PollWatch.objects.count(), 1)
        watch = PollWatch.objects.first()
        self.assertEqual(watch.user, self.user)
        self.assertEqual(watch.poll, self.poll)

    def test_watch_toggle_behavior(self):
        self.client.login(username='testuser', password='testpass123')
        self.assertEqual(PollWatch.objects.count(), 0)
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 1)
        self.assertTrue(PollWatch.objects.filter(poll=self.poll, user=self.user).exists())
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 0)
        self.assertFalse(PollWatch.objects.filter(poll=self.poll, user=self.user).exists())
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 1)
        self.assertTrue(PollWatch.objects.filter(poll=self.poll, user=self.user).exists())

    def test_unwatch_removes_record(self):
        self.client.login(username='testuser', password='testpass123')
        PollWatch.objects.create(poll=self.poll, user=self.user)
        self.assertEqual(PollWatch.objects.count(), 1)
        response = self.client.post(self.watch_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PollWatch.objects.count(), 0)

    def test_unwatch_then_watch_again(self):
        self.client.login(username='testuser', password='testpass123')
        self.assertEqual(PollWatch.objects.count(), 0)
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 1)
        self.assertTrue(PollWatch.objects.filter(poll=self.poll, user=self.user).exists())
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 0)
        self.assertFalse(PollWatch.objects.filter(poll=self.poll, user=self.user).exists())
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 1)
        self.assertTrue(PollWatch.objects.filter(poll=self.poll, user=self.user).exists())

    def test_anonymous_user_cannot_watch(self):
        self.assertEqual(PollWatch.objects.count(), 0)
        response = self.client.post(self.watch_url)
        login_url = reverse('login')
        self.assertIn(login_url, response.url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PollWatch.objects.count(), 0)

    def test_watch_requires_post(self):
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.watch_url)
        self.assertEqual(response.status_code, 405)
        self.assertEqual(PollWatch.objects.count(), 0)

    def test_different_users_can_watch_same_poll(self):
        self.client.login(username='testuser', password='testpass123')
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 1)
        self.client.logout()
        self.client.login(username='testuser2', password='testpass123')
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 2)
        self.assertTrue(PollWatch.objects.filter(poll=self.poll, user=self.user).exists())
        self.assertTrue(PollWatch.objects.filter(poll=self.poll, user=self.user2).exists())

    def test_user_watches_method(self):
        self.assertFalse(self.poll.user_watches(self.user))
        PollWatch.objects.create(poll=self.poll, user=self.user)
        self.assertTrue(self.poll.user_watches(self.user))

    def test_poll_watch_unique_constraint(self):
        PollWatch.objects.create(poll=self.poll, user=self.user)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PollWatch.objects.create(poll=self.poll, user=self.user)
        self.assertEqual(PollWatch.objects.count(), 1)


class PollWatchConcurrencyTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='testuser@example.com',
            password='testpass123'
        )
        self.poll = Poll.objects.create(
            title='Test Poll',
            url='test-poll',
            type='universal',
            show_results='complete'
        )
        self.watch_url = reverse('poll_watch', args=[self.poll.url])

    def test_concurrent_watch_should_not_crash(self):
        from bitpoll.poll import views as poll_views
        
        original_user_watches = Poll.user_watches
        
        call_count = [0]
        
        def mock_user_watches(self, user):
            call_count[0] += 1
            if call_count[0] <= 2:
                return False
            return original_user_watches(self, user)
        
        with patch.object(Poll, 'user_watches', mock_user_watches):
            self.client.login(username='testuser', password='testpass123')
            try:
                response = self.client.post(self.watch_url)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(PollWatch.objects.count(), 1)
            except IntegrityError:
                self.fail("watch view should handle IntegrityError gracefully")

    def test_watch_view_should_handle_integrity_error(self):
        from bitpoll.poll.views import watch
        from django.http import HttpRequest
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.contrib.sessions.middleware import SessionMiddleware
        from django.contrib.auth.middleware import AuthenticationMiddleware
        
        self.client.login(username='testuser', password='testpass123')
        
        PollWatch.objects.create(poll=self.poll, user=self.user)
        self.assertEqual(PollWatch.objects.count(), 1)
        
        with patch.object(Poll, 'user_watches', return_value=False):
            try:
                response = self.client.post(self.watch_url)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(PollWatch.objects.count(), 1)
            except IntegrityError:
                self.fail("watch view should handle IntegrityError when user_watches returns False but record exists")


class PollWatchTemplateTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='testuser@example.com',
            password='testpass123'
        )
        self.poll = Poll.objects.create(
            title='Test Poll',
            url='test-poll',
            type='universal',
            show_results='complete'
        )
        self.poll_url = reverse('poll', args=[self.poll.url])
        self.watch_url = reverse('poll_watch', args=[self.poll.url])

    def test_watch_button_shows_correct_state(self):
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.poll_url)
        self.assertContains(response, 'Watch Poll')
        self.assertNotContains(response, 'Unwatch Poll')
        PollWatch.objects.create(poll=self.poll, user=self.user)
        response = self.client.get(self.poll_url)
        self.assertContains(response, 'Unwatch Poll')
        self.assertNotContains(response, 'Watch Poll')

    def test_anonymous_user_no_watch_button(self):
        response = self.client.get(self.poll_url)
        self.assertNotContains(response, 'Watch Poll')
        self.assertNotContains(response, 'Unwatch Poll')

    def test_watch_then_refresh_shows_unwatch(self):
        self.client.login(username='testuser', password='testpass123')
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 1)
        response = self.client.get(self.poll_url)
        self.assertContains(response, 'Unwatch Poll')
        self.assertNotContains(response, 'Watch Poll')

    def test_unwatch_then_refresh_shows_watch(self):
        self.client.login(username='testuser', password='testpass123')
        PollWatch.objects.create(poll=self.poll, user=self.user)
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 0)
        response = self.client.get(self.poll_url)
        self.assertContains(response, 'Watch Poll')
        self.assertNotContains(response, 'Unwatch Poll')


class PollWatchNotificationTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='testuser@example.com',
            password='testpass123'
        )
        self.voter = User.objects.create_user(
            username='voter',
            email='voter@example.com',
            password='testpass123'
        )
        self.poll = Poll.objects.create(
            title='Test Poll',
            url='test-poll',
            type='universal',
            show_results='complete'
        )
        self.choice_value = ChoiceValue.objects.create(
            title='Yes',
            color='#00ff00',
            icon='check',
            poll=self.poll
        )
        self.choice = Choice.objects.create(
            text='Choice 1',
            poll=self.poll,
            sort_key=0
        )
        self.watch_url = reverse('poll_watch', args=[self.poll.url])
        self.vote_url = reverse('poll_vote', args=[self.poll.url])

    def test_watch_state_sends_notification_on_new_vote(self):
        from bitpoll.poll.models import PollWatch, Vote
        
        PollWatch.objects.create(poll=self.poll, user=self.user)
        self.assertEqual(self.poll.pollwatch_set.count(), 1)
        
        with patch('bitpoll.poll.models.PollWatch.send') as mock_send:
            response = self.client.post(self.vote_url, {
                str(self.choice.id): str(self.choice_value.id),
                'name': 'Test Voter',
                'comment': '',
            })
            
            self.assertEqual(mock_send.call_count, 1)
            call_args = mock_send.call_args
            self.assertEqual(call_args[1]['vote'].name, 'Test Voter')

    def test_unwatch_stops_notifications_on_new_vote(self):
        from bitpoll.poll.models import PollWatch, Vote
        
        PollWatch.objects.create(poll=self.poll, user=self.user)
        self.assertEqual(self.poll.pollwatch_set.count(), 1)
        
        self.client.login(username='testuser', password='testpass123')
        response = self.client.post(self.watch_url)
        self.assertEqual(self.poll.pollwatch_set.count(), 0)
        self.client.logout()
        
        self.client.login(username='voter', password='testpass123')
        
        with patch('bitpoll.poll.models.PollWatch.send') as mock_send:
            response = self.client.post(self.vote_url, {
                str(self.choice.id): str(self.choice_value.id),
                'name': 'Test Voter',
                'comment': '',
            })
            
            self.assertEqual(mock_send.call_count, 0)

    def test_send_mail_called_when_watching(self):
        from django.core.mail import send_mail
        
        PollWatch.objects.create(poll=self.poll, user=self.user)
        
        with patch('bitpoll.poll.models.send_mail') as mock_send_mail:
            response = self.client.post(self.vote_url, {
                str(self.choice.id): str(self.choice_value.id),
                'name': 'Test Voter',
                'comment': '',
            })
            
            self.assertEqual(mock_send_mail.call_count, 1)
            call_args = mock_send_mail.call_args
            self.assertIn('Test Poll', call_args[0][0])
            self.assertIn(self.user.email, call_args[0][3])

    def test_send_mail_not_called_after_unwatch(self):
        from django.core.mail import send_mail
        
        PollWatch.objects.create(poll=self.poll, user=self.user)
        
        self.client.login(username='testuser', password='testpass123')
        response = self.client.post(self.watch_url)
        self.assertEqual(PollWatch.objects.count(), 0)
        self.client.logout()
        
        with patch('bitpoll.poll.models.send_mail') as mock_send_mail:
            response = self.client.post(self.vote_url, {
                str(self.choice.id): str(self.choice_value.id),
                'name': 'Test Voter 2',
                'comment': '',
            })
            
            self.assertEqual(mock_send_mail.call_count, 0)

    def test_multiple_watchers_receive_notifications(self):
        from django.core.mail import send_mail
        
        user2 = User.objects.create_user(
            username='watcher2',
            email='watcher2@example.com',
            password='testpass123'
        )
        
        PollWatch.objects.create(poll=self.poll, user=self.user)
        PollWatch.objects.create(poll=self.poll, user=user2)
        self.assertEqual(self.poll.pollwatch_set.count(), 2)
        
        with patch('bitpoll.poll.models.send_mail') as mock_send_mail:
            response = self.client.post(self.vote_url, {
                str(self.choice.id): str(self.choice_value.id),
                'name': 'Test Voter',
                'comment': '',
            })
            
            self.assertEqual(mock_send_mail.call_count, 2)
            email_recipients = [call[0][3] for call in mock_send_mail.call_args_list]
            self.assertIn([self.user.email], email_recipients)
            self.assertIn([user2.email], email_recipients)

    def test_editing_vote_does_not_trigger_notification(self):
        from django.core.mail import send_mail
        from bitpoll.poll.models import Vote, VoteChoice
        from django.utils import timezone
        
        PollWatch.objects.create(poll=self.poll, user=self.user)
        
        with patch('bitpoll.poll.models.send_mail') as mock_send_mail:
            response = self.client.post(self.vote_url, {
                str(self.choice.id): str(self.choice_value.id),
                'name': 'Test Voter',
                'comment': '',
            })
            self.assertEqual(mock_send_mail.call_count, 1)
        
        vote = Vote.objects.filter(poll=self.poll, name='Test Voter').first()
        self.assertIsNotNone(vote)
        
        edit_url = reverse('poll_voteEdit', args=[self.poll.url, vote.id])
        
        with patch('bitpoll.poll.models.send_mail') as mock_send_mail:
            response = self.client.post(edit_url, {
                'vote_id': str(vote.id),
                str(self.choice.id): str(self.choice_value.id),
                'name': 'Test Voter Updated',
                'comment': 'Updated comment',
            })
            
            self.assertEqual(mock_send_mail.call_count, 0)
