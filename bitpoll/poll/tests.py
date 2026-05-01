from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta

from .models import Poll, Choice, ChoiceValue, Vote, VoteChoice


User = get_user_model()


class VoteDuplicateTest(TestCase):
    def setUp(self):
        self.client = Client()
        
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        self.poll = Poll.objects.create(
            title='Test Poll',
            url='test-poll',
            type='universal',
            one_vote_per_user=True,
            anonymous_allowed=True,
            timezone_name='UTC'
        )
        
        self.choice = Choice.objects.create(
            text='Choice 1',
            poll=self.poll,
            sort_key=0
        )
        
        self.choice_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='00FF00',
            weight=1.0,
            poll=self.poll
        )
    
    def test_login_user_duplicate_vote_updates_existing(self):
        self.client.login(username='testuser', password='testpass123')
        
        vote_url = reverse('poll_vote', args=[self.poll.url])
        
        response1 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'comment': 'First vote',
        })
        
        self.assertEqual(response1.status_code, 302)
        self.assertEqual(Vote.objects.filter(poll=self.poll, user=self.user).count(), 1)
        
        vote1 = Vote.objects.get(poll=self.poll, user=self.user)
        self.assertEqual(vote1.comment, 'First vote')
        
        response2 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'comment': 'Second vote',
        })
        
        self.assertEqual(response2.status_code, 302)
        self.assertEqual(Vote.objects.filter(poll=self.poll, user=self.user).count(), 1)
        
        vote2 = Vote.objects.get(poll=self.poll, user=self.user)
        self.assertEqual(vote2.comment, 'Second vote')
        self.assertEqual(vote1.id, vote2.id)
    
    def test_anonymous_vote_edit_by_id_updates_instead_of_creates(self):
        self.poll.allow_unauthenticated_vote_changes = True
        self.poll.save()
        
        vote_url = reverse('poll_vote', args=[self.poll.url])
        
        response1 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'anonymous': 'on',
            'comment': 'First anonymous',
        })
        
        self.assertEqual(response1.status_code, 302)
        self.assertEqual(Vote.objects.filter(poll=self.poll, anonymous=True).count(), 1)
        
        vote = Vote.objects.get(poll=self.poll, anonymous=True)
        self.assertEqual(vote.comment, 'First anonymous')
        
        response2 = self.client.post(vote_url, {
            'vote_id': str(vote.id),
            str(self.choice.id): str(self.choice_value.id),
            'anonymous': 'on',
            'comment': 'Edited anonymous',
        })
        
        self.assertEqual(response2.status_code, 302)
        self.assertEqual(Vote.objects.filter(poll=self.poll, anonymous=True).count(), 1)
        
        vote.refresh_from_db()
        self.assertEqual(vote.comment, 'Edited anonymous')
    
    def test_name_vote_duplicate_updates_existing(self):
        vote_url = reverse('poll_vote', args=[self.poll.url])
        
        response1 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'name': 'John Doe',
            'comment': 'First name vote',
        })
        
        self.assertEqual(response1.status_code, 302)
        self.assertEqual(
            Vote.objects.filter(
                poll=self.poll, 
                name='John Doe', 
                user__isnull=True, 
                anonymous=False
            ).count(), 
            1
        )
        
        vote1 = Vote.objects.get(poll=self.poll, name='John Doe', user__isnull=True, anonymous=False)
        self.assertEqual(vote1.comment, 'First name vote')
        
        response2 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'name': 'John Doe',
            'comment': 'Second name vote',
        })
        
        self.assertEqual(response2.status_code, 302)
        self.assertEqual(
            Vote.objects.filter(
                poll=self.poll, 
                name='John Doe', 
                user__isnull=True, 
                anonymous=False
            ).count(), 
            1
        )
        
        vote2 = Vote.objects.get(poll=self.poll, name='John Doe', user__isnull=True, anonymous=False)
        self.assertEqual(vote2.comment, 'Second name vote')
        self.assertEqual(vote1.id, vote2.id)
    
    def test_edit_existing_vote_updates_instead_of_creates(self):
        self.client.login(username='testuser', password='testpass123')
        
        vote_url = reverse('poll_vote', args=[self.poll.url])
        
        response1 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'comment': 'Original vote',
        })
        
        self.assertEqual(response1.status_code, 302)
        self.assertEqual(Vote.objects.filter(poll=self.poll, user=self.user).count(), 1)
        
        vote = Vote.objects.get(poll=self.poll, user=self.user)
        edit_url = reverse('poll_vote', args=[self.poll.url]) + f'?vote_id={vote.id}'
        
        response2 = self.client.post(edit_url, {
            'vote_id': str(vote.id),
            str(self.choice.id): str(self.choice_value.id),
            'comment': 'Edited vote',
        })
        
        self.assertEqual(response2.status_code, 302)
        self.assertEqual(Vote.objects.filter(poll=self.poll, user=self.user).count(), 1)
        
        vote.refresh_from_db()
        self.assertEqual(vote.comment, 'Edited vote')
    
    def test_multiple_users_same_name_creates_separate_votes(self):
        vote_url = reverse('poll_vote', args=[self.poll.url])
        
        response1 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'name': 'User',
            'comment': 'First User',
        })
        
        self.assertEqual(response1.status_code, 302)
        
        self.poll.one_vote_per_user = False
        self.poll.save()
        
        response2 = self.client.post(vote_url, {
            str(self.choice.id): str(self.choice_value.id),
            'name': 'User',
            'comment': 'Second User',
        })
        
        self.assertEqual(response2.status_code, 302)
        self.assertEqual(
            Vote.objects.filter(
                poll=self.poll, 
                name='User', 
                user__isnull=True, 
                anonymous=False
            ).count(), 
            2
        )


class VoteChoiceUpdateTest(TestCase):
    def setUp(self):
        self.client = Client()
        
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        self.poll = Poll.objects.create(
            title='Test Poll',
            url='test-poll',
            type='universal',
            one_vote_per_user=True,
            anonymous_allowed=True,
            timezone_name='UTC'
        )
        
        self.choice1 = Choice.objects.create(
            text='Choice 1',
            poll=self.poll,
            sort_key=0
        )
        
        self.choice2 = Choice.objects.create(
            text='Choice 2',
            poll=self.poll,
            sort_key=1
        )
        
        self.yes_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='00FF00',
            weight=1.0,
            poll=self.poll
        )
        
        self.no_value = ChoiceValue.objects.create(
            title='No',
            icon='times',
            color='FF0000',
            weight=0.0,
            poll=self.poll
        )
    
    def test_duplicate_vote_updates_vote_choices(self):
        self.client.login(username='testuser', password='testpass123')
        
        vote_url = reverse('poll_vote', args=[self.poll.url])
        
        response1 = self.client.post(vote_url, {
            str(self.choice1.id): str(self.yes_value.id),
            str(self.choice2.id): str(self.no_value.id),
            'comment': 'First vote',
        })
        
        self.assertEqual(response1.status_code, 302)
        self.assertEqual(VoteChoice.objects.filter(vote__poll=self.poll, vote__user=self.user).count(), 2)
        
        vote = Vote.objects.get(poll=self.poll, user=self.user)
        vc1 = VoteChoice.objects.get(vote=vote, choice=self.choice1)
        vc2 = VoteChoice.objects.get(vote=vote, choice=self.choice2)
        self.assertEqual(vc1.value, self.yes_value)
        self.assertEqual(vc2.value, self.no_value)
        
        response2 = self.client.post(vote_url, {
            str(self.choice1.id): str(self.no_value.id),
            str(self.choice2.id): str(self.yes_value.id),
            'comment': 'Second vote',
        })
        
        self.assertEqual(response2.status_code, 302)
        self.assertEqual(VoteChoice.objects.filter(vote__poll=self.poll, vote__user=self.user).count(), 2)
        
        vote.refresh_from_db()
        vc1 = VoteChoice.objects.get(vote=vote, choice=self.choice1)
        vc2 = VoteChoice.objects.get(vote=vote, choice=self.choice2)
        self.assertEqual(vc1.value, self.no_value)
        self.assertEqual(vc2.value, self.yes_value)
