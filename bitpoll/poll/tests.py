from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from decimal import Decimal

from .models import Poll, Choice, ChoiceValue, Vote, VoteChoice


User = get_user_model()


class VoteDeletionStatsTest(TestCase):
    """
    Test that deleting a vote properly updates the result statistics.
    Covers both universal polls and date/time polls.
    """

    def setUp(self):
        """Set up test data"""
        # Create users
        self.owner = User.objects.create_user(
            username='owner',
            email='owner@example.com',
            password='testpass123'
        )
        self.voter1 = User.objects.create_user(
            username='voter1',
            email='voter1@example.com',
            password='testpass123'
        )
        self.voter2 = User.objects.create_user(
            username='voter2',
            email='voter2@example.com',
            password='testpass123'
        )
        
        # Create client
        self.client = Client()

    def test_universal_poll_vote_deletion_updates_stats(self):
        """
        Test that deleting a vote from a universal poll properly updates statistics.
        Scenario:
        - Poll with 2 choices: Option A, Option B
        - 3 choice values: Yes (weight=1), No (weight=0), Maybe (weight=0.5)
        - Voter1 votes: Option A=Yes, Option B=No
        - Voter2 votes: Option A=Yes, Option B=Yes
        - Initial stats: Option A has 2 Yes votes (score=2), Option B has 1 Yes, 1 No (score=1)
        - Delete Voter1's vote
        - Expected stats: Option A has 1 Yes vote (score=1), Option B has 1 Yes (score=1)
        """
        # Create universal poll
        poll = Poll.objects.create(
            title='Test Universal Poll',
            url='test-universal-poll',
            type='universal',
            user=self.owner,
            timezone_name='Europe/Berlin'
        )
        
        # Create choices
        choice_a = Choice.objects.create(
            text='Option A',
            poll=poll,
            sort_key=1
        )
        choice_b = Choice.objects.create(
            text='Option B',
            poll=poll,
            sort_key=2
        )
        
        # Create choice values
        yes_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            weight=Decimal('1.0'),
            poll=poll
        )
        no_value = ChoiceValue.objects.create(
            title='No',
            icon='times',
            color='#ff0000',
            weight=Decimal('0.0'),
            poll=poll
        )
        maybe_value = ChoiceValue.objects.create(
            title='Maybe',
            icon='question',
            color='#ffff00',
            weight=Decimal('0.5'),
            poll=poll
        )
        
        # Create votes
        # Voter1: Option A=Yes, Option B=No
        vote1 = Vote.objects.create(
            name='Voter1',
            anonymous=False,
            date_created=timezone.now(),
            comment='',
            poll=poll,
            user=self.voter1
        )
        VoteChoice.objects.create(
            comment='',
            value=yes_value,
            vote=vote1,
            choice=choice_a
        )
        VoteChoice.objects.create(
            comment='',
            value=no_value,
            vote=vote1,
            choice=choice_b
        )
        
        # Voter2: Option A=Yes, Option B=Yes
        vote2 = Vote.objects.create(
            name='Voter2',
            anonymous=False,
            date_created=timezone.now(),
            comment='',
            poll=poll,
            user=self.voter2
        )
        VoteChoice.objects.create(
            comment='',
            value=yes_value,
            vote=vote2,
            choice=choice_a
        )
        VoteChoice.objects.create(
            comment='',
            value=yes_value,
            vote=vote2,
            choice=choice_b
        )
        
        # Verify initial state
        self.assertEqual(Vote.objects.filter(poll=poll).count(), 2)
        self.assertEqual(VoteChoice.objects.filter(vote__poll=poll).count(), 4)
        
        # Get initial stats by accessing the poll page
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll', args=[poll.url]))
        
        # Check initial stats in context
        stats = response.context['stats']
        
        # Find stats for each choice
        choice_a_stat = None
        choice_b_stat = None
        for stat in stats:
            if stat['text']['id'] == choice_a.id:
                choice_a_stat = stat
            elif stat['text']['id'] == choice_b.id:
                choice_b_stat = stat
        
        # Verify initial stats:
        # Option A: 2 Yes votes (score=2, avg=1.0)
        # Option B: 1 Yes, 1 No (score=1, avg=0.5)
        self.assertIsNotNone(choice_a_stat)
        self.assertIsNotNone(choice_b_stat)
        self.assertEqual(choice_a_stat['count'], Decimal('2.0'))  # Total score
        self.assertEqual(choice_a_stat['score'], Decimal('1.0'))  # Average score
        self.assertEqual(choice_b_stat['count'], Decimal('1.0'))  # Total score
        self.assertEqual(choice_b_stat['score'], Decimal('0.5'))  # Average score
        
        # Check yes/no counts in choices
        choice_a_yes_count = 0
        choice_b_yes_count = 0
        choice_b_no_count = 0
        
        for stat in stats:
            for choice_val in stat['choices']:
                if stat['text']['id'] == choice_a.id and choice_val['title'] == 'Yes':
                    choice_a_yes_count = choice_val['count']
                elif stat['text']['id'] == choice_b.id and choice_val['title'] == 'Yes':
                    choice_b_yes_count = choice_val['count']
                elif stat['text']['id'] == choice_b.id and choice_val['title'] == 'No':
                    choice_b_no_count = choice_val['count']
        
        self.assertEqual(choice_a_yes_count, 2)
        self.assertEqual(choice_b_yes_count, 1)
        self.assertEqual(choice_b_no_count, 1)
        
        # Now delete Voter1's vote through the actual delete view
        # First go to delete confirmation page
        delete_url = reverse('poll_voteDelete', args=[poll.url, vote1.id])
        response = self.client.get(delete_url)
        self.assertEqual(response.status_code, 200)
        
        # Then POST to confirm deletion
        response = self.client.post(delete_url, {'Delete': 'Delete'}, follow=True)
        self.assertEqual(response.status_code, 200)
        
        # Verify vote was deleted
        self.assertEqual(Vote.objects.filter(poll=poll).count(), 1)
        self.assertFalse(Vote.objects.filter(id=vote1.id).exists())
        # VoteChoice should be cascade deleted
        self.assertEqual(VoteChoice.objects.filter(vote__poll=poll).count(), 2)
        
        # Get updated stats
        response = self.client.get(reverse('poll', args=[poll.url]))
        stats = response.context['stats']
        
        # Find stats for each choice
        choice_a_stat = None
        choice_b_stat = None
        for stat in stats:
            if stat['text']['id'] == choice_a.id:
                choice_a_stat = stat
            elif stat['text']['id'] == choice_b.id:
                choice_b_stat = stat
        
        # Verify updated stats after deleting Voter1:
        # Only Voter2's vote remains
        # Option A: 1 Yes vote (score=1, avg=1.0)
        # Option B: 1 Yes vote (score=1, avg=1.0)
        self.assertIsNotNone(choice_a_stat)
        self.assertIsNotNone(choice_b_stat)
        self.assertEqual(choice_a_stat['count'], Decimal('1.0'))  # Total score
        self.assertEqual(choice_a_stat['score'], Decimal('1.0'))  # Average score
        self.assertEqual(choice_b_stat['count'], Decimal('1.0'))  # Total score
        self.assertEqual(choice_b_stat['score'], Decimal('1.0'))  # Average score
        
        # Check yes/no counts after deletion
        choice_a_yes_count = 0
        choice_b_yes_count = 0
        choice_b_no_count = 0
        
        for stat in stats:
            for choice_val in stat['choices']:
                if stat['text']['id'] == choice_a.id and choice_val['title'] == 'Yes':
                    choice_a_yes_count = choice_val['count']
                elif stat['text']['id'] == choice_b.id and choice_val['title'] == 'Yes':
                    choice_b_yes_count = choice_val['count']
                elif stat['text']['id'] == choice_b.id and choice_val['title'] == 'No':
                    choice_b_no_count = choice_val['count']
        
        self.assertEqual(choice_a_yes_count, 1)
        self.assertEqual(choice_b_yes_count, 1)
        self.assertEqual(choice_b_no_count, 0)  # No count should be 0 now
        
    def test_datetime_poll_vote_deletion_updates_stats(self):
        """
        Test that deleting a vote from a date/time poll properly updates statistics.
        Similar to universal poll test but uses date/time choices.
        """
        # Create datetime poll
        poll = Poll.objects.create(
            title='Test DateTime Poll',
            url='test-datetime-poll',
            type='datetime',
            user=self.owner,
            timezone_name='Europe/Berlin'
        )
        
        # Create datetime choices
        from datetime import datetime
        import pytz
        tz = pytz.timezone('Europe/Berlin')
        
        choice1 = Choice.objects.create(
            text='',
            date=tz.localize(datetime(2026, 6, 1, 10, 0)),
            poll=poll,
            sort_key=1
        )
        choice2 = Choice.objects.create(
            text='',
            date=tz.localize(datetime(2026, 6, 2, 14, 0)),
            poll=poll,
            sort_key=2
        )
        
        # Create choice values (same as universal poll)
        yes_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            weight=Decimal('1.0'),
            poll=poll
        )
        no_value = ChoiceValue.objects.create(
            title='No',
            icon='times',
            color='#ff0000',
            weight=Decimal('0.0'),
            poll=poll
        )
        
        # Create votes
        # Voter1: Time1=Yes, Time2=No
        vote1 = Vote.objects.create(
            name='Voter1',
            anonymous=False,
            date_created=timezone.now(),
            comment='',
            poll=poll,
            user=self.voter1
        )
        VoteChoice.objects.create(
            comment='',
            value=yes_value,
            vote=vote1,
            choice=choice1
        )
        VoteChoice.objects.create(
            comment='',
            value=no_value,
            vote=vote1,
            choice=choice2
        )
        
        # Voter2: Time1=Yes, Time2=Yes
        vote2 = Vote.objects.create(
            name='Voter2',
            anonymous=False,
            date_created=timezone.now(),
            comment='',
            poll=poll,
            user=self.voter2
        )
        VoteChoice.objects.create(
            comment='',
            value=yes_value,
            vote=vote2,
            choice=choice1
        )
        VoteChoice.objects.create(
            comment='',
            value=yes_value,
            vote=vote2,
            choice=choice2
        )
        
        # Verify initial state
        self.assertEqual(Vote.objects.filter(poll=poll).count(), 2)
        self.assertEqual(VoteChoice.objects.filter(vote__poll=poll).count(), 4)
        
        # Get initial stats
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll', args=[poll.url]))
        stats = response.context['stats']
        
        # Find stats for each choice
        choice1_stat = None
        choice2_stat = None
        for stat in stats:
            if stat['text']['id'] == choice1.id:
                choice1_stat = stat
            elif stat['text']['id'] == choice2.id:
                choice2_stat = stat
        
        # Verify initial stats
        self.assertIsNotNone(choice1_stat)
        self.assertIsNotNone(choice2_stat)
        self.assertEqual(choice1_stat['count'], Decimal('2.0'))  # 2 Yes votes
        self.assertEqual(choice2_stat['count'], Decimal('1.0'))  # 1 Yes, 1 No
        
        # Check yes/no counts
        choice1_yes_count = 0
        choice2_yes_count = 0
        choice2_no_count = 0
        
        for stat in stats:
            for choice_val in stat['choices']:
                if stat['text']['id'] == choice1.id and choice_val['title'] == 'Yes':
                    choice1_yes_count = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'Yes':
                    choice2_yes_count = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'No':
                    choice2_no_count = choice_val['count']
        
        self.assertEqual(choice1_yes_count, 2)
        self.assertEqual(choice2_yes_count, 1)
        self.assertEqual(choice2_no_count, 1)
        
        # Delete Voter1's vote (who is the only No vote for Time2)
        delete_url = reverse('poll_voteDelete', args=[poll.url, vote1.id])
        response = self.client.post(delete_url, {'Delete': 'Delete'}, follow=True)
        self.assertEqual(response.status_code, 200)
        
        # Verify vote was deleted
        self.assertEqual(Vote.objects.filter(poll=poll).count(), 1)
        self.assertEqual(VoteChoice.objects.filter(vote__poll=poll).count(), 2)
        
        # Get updated stats
        response = self.client.get(reverse('poll', args=[poll.url]))
        stats = response.context['stats']
        
        # Find stats for each choice
        choice1_stat = None
        choice2_stat = None
        for stat in stats:
            if stat['text']['id'] == choice1.id:
                choice1_stat = stat
            elif stat['text']['id'] == choice2.id:
                choice2_stat = stat
        
        # Verify updated stats - only Voter2's vote remains
        self.assertIsNotNone(choice1_stat)
        self.assertIsNotNone(choice2_stat)
        self.assertEqual(choice1_stat['count'], Decimal('1.0'))  # 1 Yes vote
        self.assertEqual(choice2_stat['count'], Decimal('1.0'))  # 1 Yes vote
        
        # Check yes/no counts after deletion
        choice1_yes_count = 0
        choice2_yes_count = 0
        choice2_no_count = 0
        
        for stat in stats:
            for choice_val in stat['choices']:
                if stat['text']['id'] == choice1.id and choice_val['title'] == 'Yes':
                    choice1_yes_count = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'Yes':
                    choice2_yes_count = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'No':
                    choice2_no_count = choice_val['count']
        
        self.assertEqual(choice1_yes_count, 1)
        self.assertEqual(choice2_yes_count, 1)
        self.assertEqual(choice2_no_count, 0)  # No votes for Time2 should be 0 now

    def test_date_poll_vote_deletion_updates_stats(self):
        """
        Test that deleting a vote from a date-only poll properly updates statistics.
        """
        # Create date poll
        poll = Poll.objects.create(
            title='Test Date Poll',
            url='test-date-poll',
            type='date',
            user=self.owner,
            timezone_name='Europe/Berlin'
        )
        
        # Create date choices
        from datetime import datetime
        import pytz
        tz = pytz.UTC  # Date polls use UTC
        
        choice1 = Choice.objects.create(
            text='',
            date=tz.localize(datetime(2026, 6, 1, 0, 0)),
            poll=poll,
            sort_key=1
        )
        choice2 = Choice.objects.create(
            text='',
            date=tz.localize(datetime(2026, 6, 2, 0, 0)),
            poll=poll,
            sort_key=2
        )
        choice3 = Choice.objects.create(
            text='',
            date=tz.localize(datetime(2026, 6, 3, 0, 0)),
            poll=poll,
            sort_key=3
        )
        
        # Create choice values
        yes_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            weight=Decimal('1.0'),
            poll=poll
        )
        no_value = ChoiceValue.objects.create(
            title='No',
            icon='times',
            color='#ff0000',
            weight=Decimal('0.0'),
            poll=poll
        )
        
        # Create votes
        # Voter1: Day1=Yes, Day2=No, Day3=Yes
        vote1 = Vote.objects.create(
            name='Voter1',
            anonymous=False,
            date_created=timezone.now(),
            comment='',
            poll=poll,
            user=self.voter1
        )
        VoteChoice.objects.create(comment='', value=yes_value, vote=vote1, choice=choice1)
        VoteChoice.objects.create(comment='', value=no_value, vote=vote1, choice=choice2)
        VoteChoice.objects.create(comment='', value=yes_value, vote=vote1, choice=choice3)
        
        # Voter2: Day1=Yes, Day2=Yes, Day3=No
        vote2 = Vote.objects.create(
            name='Voter2',
            anonymous=False,
            date_created=timezone.now(),
            comment='',
            poll=poll,
            user=self.voter2
        )
        VoteChoice.objects.create(comment='', value=yes_value, vote=vote2, choice=choice1)
        VoteChoice.objects.create(comment='', value=yes_value, vote=vote2, choice=choice2)
        VoteChoice.objects.create(comment='', value=no_value, vote=vote2, choice=choice3)
        
        # Verify initial state
        self.assertEqual(Vote.objects.filter(poll=poll).count(), 2)
        self.assertEqual(VoteChoice.objects.filter(vote__poll=poll).count(), 6)
        
        # Get initial stats
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll', args=[poll.url]))
        stats = response.context['stats']
        
        # Check initial counts
        day1_yes = 0
        day2_yes = 0
        day2_no = 0
        day3_yes = 0
        day3_no = 0
        
        for stat in stats:
            for choice_val in stat['choices']:
                if stat['text']['id'] == choice1.id and choice_val['title'] == 'Yes':
                    day1_yes = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'Yes':
                    day2_yes = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'No':
                    day2_no = choice_val['count']
                elif stat['text']['id'] == choice3.id and choice_val['title'] == 'Yes':
                    day3_yes = choice_val['count']
                elif stat['text']['id'] == choice3.id and choice_val['title'] == 'No':
                    day3_no = choice_val['count']
        
        # Initial state:
        # Day1: 2 Yes
        # Day2: 1 Yes, 1 No
        # Day3: 1 Yes, 1 No
        self.assertEqual(day1_yes, 2)
        self.assertEqual(day2_yes, 1)
        self.assertEqual(day2_no, 1)
        self.assertEqual(day3_yes, 1)
        self.assertEqual(day3_no, 1)
        
        # Delete Voter1's vote (who is the only No for Day2 and only Yes for Day3)
        delete_url = reverse('poll_voteDelete', args=[poll.url, vote1.id])
        response = self.client.post(delete_url, {'Delete': 'Delete'}, follow=True)
        self.assertEqual(response.status_code, 200)
        
        # Verify vote was deleted
        self.assertEqual(Vote.objects.filter(poll=poll).count(), 1)
        self.assertEqual(VoteChoice.objects.filter(vote__poll=poll).count(), 3)
        
        # Get updated stats
        response = self.client.get(reverse('poll', args=[poll.url]))
        stats = response.context['stats']
        
        # Check updated counts
        day1_yes = 0
        day2_yes = 0
        day2_no = 0
        day3_yes = 0
        day3_no = 0
        
        for stat in stats:
            for choice_val in stat['choices']:
                if stat['text']['id'] == choice1.id and choice_val['title'] == 'Yes':
                    day1_yes = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'Yes':
                    day2_yes = choice_val['count']
                elif stat['text']['id'] == choice2.id and choice_val['title'] == 'No':
                    day2_no = choice_val['count']
                elif stat['text']['id'] == choice3.id and choice_val['title'] == 'Yes':
                    day3_yes = choice_val['count']
                elif stat['text']['id'] == choice3.id and choice_val['title'] == 'No':
                    day3_no = choice_val['count']
        
        # After deleting Voter1, only Voter2's vote remains:
        # Day1: 1 Yes
        # Day2: 1 Yes, 0 No (Voter1 was the only No)
        # Day3: 0 Yes, 1 No (Voter1 was the only Yes)
        self.assertEqual(day1_yes, 1)
        self.assertEqual(day2_yes, 1)
        self.assertEqual(day2_no, 0)  # No count should be 0
        self.assertEqual(day3_yes, 0)  # Yes count should be 0
        self.assertEqual(day3_no, 1)
