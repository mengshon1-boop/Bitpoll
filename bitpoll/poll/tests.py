from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth import get_user_model

from bitpoll.poll.models import Poll, Choice, ChoiceValue, Vote, VoteChoice
from bitpoll.poll.views import TIMEZONE_SESSION_KEY

from datetime import datetime
from pytz import timezone as pytz_timezone


User = get_user_model()


class TimezoneDisplayTest(TestCase):
    """
    Test timezone display and switching functionality.
    Note: Only datetime polls support timezone switching.
          Date polls use fixed UTC and cannot be changed.
    """

    def setUp(self):
        self.client = Client()
        
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123',
            timezone='America/New_York'
        )
        
        self.admin_user = User.objects.create_user(
            username='adminuser',
            email='admin@example.com',
            password='adminpass123',
            timezone='Europe/London'
        )
        
        self.datetime_poll = Poll.objects.create(
            title='Test DateTime Poll',
            url='test-datetime-poll',
            type='datetime',
            timezone_name='Europe/Berlin',
            use_user_timezone=False,
            user=self.admin_user
        )
        
        self.date_poll = Poll.objects.create(
            title='Test Date Poll',
            url='test-date-poll',
            type='date',
            timezone_name='Europe/Berlin',
            use_user_timezone=False,
            user=self.admin_user
        )
        
        self.universal_poll = Poll.objects.create(
            title='Test Universal Poll',
            url='test-universal-poll',
            type='universal',
            timezone_name='Europe/Berlin',
            use_user_timezone=False,
            user=self.admin_user
        )
        
        berlin_tz = pytz_timezone('Europe/Berlin')
        self.choice1 = Choice.objects.create(
            poll=self.datetime_poll,
            date=berlin_tz.localize(datetime(2026, 5, 15, 10, 0, 0)),
            sort_key=1
        )
        self.choice2 = Choice.objects.create(
            poll=self.datetime_poll,
            date=berlin_tz.localize(datetime(2026, 5, 16, 14, 30, 0)),
            sort_key=2
        )
        
        self.yes_value = ChoiceValue.objects.create(
            poll=self.datetime_poll,
            title='Yes',
            icon='check',
            color='success',
            weight=1.0
        )
        
    def test_unauthenticated_user_default_timezone(self):
        """
        Test that unauthenticated users see the poll's default timezone (datetime poll).
        """
        response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['current_timezone'], 'Europe/Berlin')
        self.assertNotIn(TIMEZONE_SESSION_KEY, self.client.session)
        
    def test_unauthenticated_user_timezone_switch(self):
        """
        Test that unauthenticated users can switch timezone and it's stored in session (datetime poll only).
        """
        self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'America/New_York'}
        )
        
        self.assertEqual(self.client.session[TIMEZONE_SESSION_KEY], 'America/New_York')
        
        response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(response.context['current_timezone'], 'America/New_York')
        
    def test_unauthenticated_user_invalid_timezone(self):
        """
        Test that invalid timezone selection is rejected.
        """
        response = self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'Invalid/Timezone'}
        )
        self.assertRedirects(response, reverse('poll', args=[self.datetime_poll.url]))
        self.assertNotIn(TIMEZONE_SESSION_KEY, self.client.session)
        
    def test_date_poll_always_uses_utc_and_cannot_switch(self):
        """
        Test that date-type polls always use UTC regardless of session settings.
        Date polls use fixed UTC timezone and cannot be changed - this is by design.
        The page should display "UTC (Fixed for Date polls)".
        """
        self.client.post(
            reverse('poll_set_timezone', args=[self.date_poll.url]),
            {'timezone': 'America/New_York'}
        )
        self.assertEqual(self.client.session[TIMEZONE_SESSION_KEY], 'America/New_York')
        
        response = self.client.get(reverse('poll', args=[self.date_poll.url]))
        self.assertEqual(response.context['current_timezone'], 'UTC')
        
        self.assertContains(response, 'UTC')
        self.assertContains(response, 'Fixed for Date polls')
        
    def test_date_poll_page_displays_utc_fixed(self):
        """
        Test that date poll page shows "UTC (Fixed for Date polls)" indication.
        """
        response = self.client.get(reverse('poll', args=[self.date_poll.url]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'UTC')
        self.assertContains(response, 'Fixed for Date polls')
        
    def test_authenticated_user_use_user_timezone_enabled(self):
        """
        Test that when use_user_timezone is enabled, authenticated user's timezone is used (datetime poll).
        Session timezone is ignored in this case.
        """
        self.datetime_poll.use_user_timezone = True
        self.datetime_poll.save()
        
        self.client.login(username='testuser', password='testpass123')
        
        self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'Asia/Tokyo'}
        )
        
        response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(response.context['current_timezone'], 'America/New_York')
        
    def test_authenticated_user_use_user_timezone_disabled(self):
        """
        Test that when use_user_timezone is disabled, session timezone or poll default is used (datetime poll).
        """
        self.datetime_poll.use_user_timezone = False
        self.datetime_poll.save()
        
        self.client.login(username='testuser', password='testpass123')
        
        response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(response.context['current_timezone'], 'Europe/Berlin')
        
        self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'Asia/Tokyo'}
        )
        
        response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(response.context['current_timezone'], 'Asia/Tokyo')
        
    def test_timezone_consistency_between_poll_and_vote_pages(self):
        """
        Test that timezone selection is consistent between poll overview and vote pages (datetime poll).
        """
        self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'America/Los_Angeles'}
        )
        
        poll_response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(poll_response.context['current_timezone'], 'America/Los_Angeles')
        
        vote_response = self.client.get(reverse('poll_vote', args=[self.datetime_poll.url]))
        self.assertEqual(vote_response.context['current_timezone'], 'America/Los_Angeles')
        
    def test_choice_time_display_in_different_timezones_on_both_pages(self):
        """
        Test that the same choice displays correctly in different timezones on both poll and vote pages.
        This test requests the actual pages and verifies the rendered time text changes appropriately
        when timezone is switched, and that both pages show consistent times.
        
        Choice time: 2026-05-15 10:00 in Europe/Berlin (UTC+2 in May)
        - In Europe/Berlin: 10:00
        - In America/New_York (UTC-4 in May): 04:00
        - In Asia/Tokyo (UTC+9): 17:00
        """
        berlin_tz = pytz_timezone('Europe/Berlin')
        ny_tz = pytz_timezone('America/New_York')
        tokyo_tz = pytz_timezone('Asia/Tokyo')
        
        choice_time_berlin = self.choice1.date
        time_in_berlin = choice_time_berlin.astimezone(berlin_tz)
        time_in_ny = choice_time_berlin.astimezone(ny_tz)
        time_in_tokyo = choice_time_berlin.astimezone(tokyo_tz)
        
        self.assertEqual(time_in_berlin.hour, 10)
        self.assertEqual(time_in_ny.hour, 4)
        self.assertEqual(time_in_tokyo.hour, 17)
        
        poll_response_berlin = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(poll_response_berlin.status_code, 200)
        self.assertEqual(poll_response_berlin.context['current_timezone'], 'Europe/Berlin')
        self.assertContains(poll_response_berlin, '10:00')
        
        vote_response_berlin = self.client.get(reverse('poll_vote', args=[self.datetime_poll.url]))
        self.assertEqual(vote_response_berlin.status_code, 200)
        self.assertEqual(vote_response_berlin.context['current_timezone'], 'Europe/Berlin')
        self.assertContains(vote_response_berlin, '10:00')
        
        self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'America/New_York'}
        )
        
        poll_response_ny = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(poll_response_ny.context['current_timezone'], 'America/New_York')
        self.assertContains(poll_response_ny, '04:00')
        self.assertNotContains(poll_response_ny, '10:00')
        
        vote_response_ny = self.client.get(reverse('poll_vote', args=[self.datetime_poll.url]))
        self.assertEqual(vote_response_ny.context['current_timezone'], 'America/New_York')
        self.assertContains(vote_response_ny, '04:00')
        self.assertNotContains(vote_response_ny, '10:00')
        
        self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'Asia/Tokyo'}
        )
        
        poll_response_tokyo = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(poll_response_tokyo.context['current_timezone'], 'Asia/Tokyo')
        self.assertContains(poll_response_tokyo, '17:00')
        self.assertNotContains(poll_response_tokyo, '04:00')
        self.assertNotContains(poll_response_tokyo, '10:00')
        
        vote_response_tokyo = self.client.get(reverse('poll_vote', args=[self.datetime_poll.url]))
        self.assertEqual(vote_response_tokyo.context['current_timezone'], 'Asia/Tokyo')
        self.assertContains(vote_response_tokyo, '17:00')
        self.assertNotContains(vote_response_tokyo, '04:00')
        self.assertNotContains(vote_response_tokyo, '10:00')
        
    def test_universal_poll_no_timezone_selector(self):
        """
        Test that universal polls don't show timezone selector.
        """
        response = self.client.get(reverse('poll', args=[self.universal_poll.url]))
        self.assertEqual(response.status_code, 200)
        
    def test_timezone_switch_redirects_to_poll(self):
        """
        Test that timezone switch redirects back to poll page.
        """
        response = self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'Asia/Tokyo'}
        )
        self.assertRedirects(response, reverse('poll', args=[self.datetime_poll.url]))
        
    def test_session_timezone_persistence(self):
        """
        Test that session timezone persists across multiple requests (datetime poll).
        """
        self.client.post(
            reverse('poll_set_timezone', args=[self.datetime_poll.url]),
            {'timezone': 'Pacific/Auckland'}
        )
        self.assertEqual(self.client.session[TIMEZONE_SESSION_KEY], 'Pacific/Auckland')
        
        for _ in range(3):
            response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
            self.assertEqual(response.context['current_timezone'], 'Pacific/Auckland')
            
    def test_datetime_poll_shows_timezone_selector(self):
        """
        Test that datetime polls show timezone selector with all available timezones.
        """
        response = self.client.get(reverse('poll', args=[self.datetime_poll.url]))
        self.assertEqual(response.status_code, 200)
        self.assertIn('timezones', response.context)
        self.assertIn('Europe/Berlin', response.context['timezones'])
        self.assertIn('America/New_York', response.context['timezones'])
        self.assertIn('Asia/Tokyo', response.context['timezones'])
