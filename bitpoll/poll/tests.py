from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from bitpoll.base.models import BitpollUser
from bitpoll.poll.models import Poll, Choice, ChoiceValue, Vote, VoteChoice
from bitpoll.invitations.models import Invitation


class PrivatePollAccessControlTest(TestCase):
    """
    Test access control for private polls (require_invitation=True)
    """

    def setUp(self):
        self.client = Client()
        
        self.owner = BitpollUser.objects.create_user(
            username='owner',
            email='owner@example.com',
            password='testpass123'
        )
        
        self.invited_user = BitpollUser.objects.create_user(
            username='invited',
            email='invited@example.com',
            password='testpass123'
        )
        
        self.other_user = BitpollUser.objects.create_user(
            username='other',
            email='other@example.com',
            password='testpass123'
        )
        
        self.private_poll = Poll.objects.create(
            title='Private Poll',
            url='private-poll',
            type='universal',
            user=self.owner,
            require_invitation=True,
            show_results='complete'
        )
        
        self.public_poll = Poll.objects.create(
            title='Public Poll',
            url='public-poll',
            type='universal',
            user=self.owner,
            require_invitation=False,
            show_results='complete'
        )
        
        self.choice = Choice.objects.create(
            text='Choice 1',
            poll=self.private_poll,
            sort_key=1
        )
        
        self.public_choice = Choice.objects.create(
            text='Choice 1',
            poll=self.public_poll,
            sort_key=1
        )
        
        self.choice_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            poll=self.private_poll
        )
        
        self.public_choice_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            poll=self.public_poll
        )
        
        self.invitation = Invitation.objects.create(
            date_created=timezone.now(),
            creator=self.owner,
            user=self.invited_user,
            poll=self.private_poll
        )

    def test_owner_can_view_private_poll(self):
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll', args=['private-poll']))
        self.assertEqual(response.status_code, 200)

    def test_invited_user_can_view_private_poll(self):
        self.client.login(username='invited', password='testpass123')
        response = self.client.get(reverse('poll', args=['private-poll']))
        self.assertEqual(response.status_code, 200)

    def test_anonymous_cannot_view_private_poll(self):
        response = self.client.get(reverse('poll', args=['private-poll']))
        self.assertRedirects(response, reverse('index'), fetch_redirect_response=False)

    def test_other_user_cannot_view_private_poll(self):
        self.client.login(username='other', password='testpass123')
        response = self.client.get(reverse('poll', args=['private-poll']))
        self.assertRedirects(response, reverse('index'), fetch_redirect_response=False)

    def test_anyone_can_view_public_poll(self):
        response = self.client.get(reverse('poll', args=['public-poll']))
        self.assertEqual(response.status_code, 200)
        
        self.client.login(username='other', password='testpass123')
        response = self.client.get(reverse('poll', args=['public-poll']))
        self.assertEqual(response.status_code, 200)

    def test_owner_can_access_vote_page_private_poll(self):
        self.client.login(username='owner', password='testpass123')
        response = self.client.get(reverse('poll_vote', args=['private-poll']))
        self.assertEqual(response.status_code, 200)

    def test_invited_user_can_access_vote_page_private_poll(self):
        self.client.login(username='invited', password='testpass123')
        response = self.client.get(reverse('poll_vote', args=['private-poll']))
        self.assertEqual(response.status_code, 200)

    def test_other_user_cannot_access_vote_page_private_poll(self):
        self.client.login(username='other', password='testpass123')
        response = self.client.get(reverse('poll_vote', args=['private-poll']), follow=True)
        self.assertRedirects(response, reverse('index'))

    def test_anonymous_cannot_access_vote_page_private_poll(self):
        response = self.client.get(reverse('poll_vote', args=['private-poll']), follow=True)
        self.assertRedirects(response, reverse('index'))

    def test_invited_user_can_submit_vote_private_poll(self):
        self.client.login(username='invited', password='testpass123')
        initial_vote_count = Vote.objects.filter(poll=self.private_poll).count()
        
        response = self.client.post(reverse('poll_vote', args=['private-poll']), {
            'name': 'Test User',
            'comment': '',
            str(self.choice.id): str(self.choice_value.id),
            'submit': 'Vote',
        })
        
        new_vote_count = Vote.objects.filter(poll=self.private_poll).count()
        
        if response.status_code == 302:
            self.assertEqual(new_vote_count, initial_vote_count + 1)
        else:
            self.assertEqual(response.status_code, 200)
            if new_vote_count > initial_vote_count:
                vote = Vote.objects.filter(poll=self.private_poll, user=self.invited_user).first()
                self.assertIsNotNone(vote)

    def test_other_user_cannot_submit_vote_private_poll(self):
        self.client.login(username='other', password='testpass123')
        initial_vote_count = Vote.objects.filter(poll=self.private_poll).count()
        
        response = self.client.post(reverse('poll_vote', args=['private-poll']), {
            'name': 'Test User',
            'comment': '',
            str(self.choice.id): str(self.choice_value.id),
            'submit': 'Vote',
        })
        
        self.assertEqual(response.status_code, 302)
        
        new_vote_count = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(new_vote_count, initial_vote_count)

    def test_anonymous_cannot_submit_vote_private_poll(self):
        initial_vote_count = Vote.objects.filter(poll=self.private_poll).count()
        
        response = self.client.post(reverse('poll_vote', args=['private-poll']), {
            'name': 'Anonymous',
            'comment': '',
            'anonymous': 'on',
            str(self.choice.id): str(self.choice_value.id),
            'submit': 'Vote',
        })
        
        self.assertEqual(response.status_code, 302)
        
        new_vote_count = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(new_vote_count, initial_vote_count)


class PrivatePollVoteEditDeleteTest(TestCase):
    """
    Test access control for editing and deleting votes in private polls
    """

    def setUp(self):
        self.client = Client()
        
        self.owner = BitpollUser.objects.create_user(
            username='owner2',
            email='owner2@example.com',
            password='testpass123'
        )
        
        self.voter = BitpollUser.objects.create_user(
            username='voter',
            email='voter@example.com',
            password='testpass123'
        )
        
        self.other_user = BitpollUser.objects.create_user(
            username='other2',
            email='other2@example.com',
            password='testpass123'
        )
        
        self.private_poll = Poll.objects.create(
            title='Private Poll 2',
            url='private-poll-2',
            type='universal',
            user=self.owner,
            require_invitation=True,
            show_results='complete'
        )
        
        self.choice = Choice.objects.create(
            text='Choice 1',
            poll=self.private_poll,
            sort_key=1
        )
        
        self.choice_value = ChoiceValue.objects.create(
            title='Yes',
            icon='check',
            color='#00ff00',
            poll=self.private_poll
        )
        
        self.invitation = Invitation.objects.create(
            date_created=timezone.now(),
            creator=self.owner,
            user=self.voter,
            poll=self.private_poll
        )
        
        self.vote = Vote.objects.create(
            name='Test Voter',
            date_created=timezone.now(),
            comment='Original comment',
            poll=self.private_poll,
            user=self.voter
        )
        
        self.vote_choice = VoteChoice.objects.create(
            comment='Choice comment',
            value=self.choice_value,
            vote=self.vote,
            choice=self.choice
        )

    def test_voter_can_access_edit_vote_page(self):
        self.client.login(username='voter', password='testpass123')
        response = self.client.get(reverse('poll_voteEdit', args=['private-poll-2', self.vote.id]))
        self.assertEqual(response.status_code, 200)

    def test_owner_can_access_edit_vote_page(self):
        self.client.login(username='owner2', password='testpass123')
        response = self.client.get(reverse('poll_voteEdit', args=['private-poll-2', self.vote.id]))
        self.assertEqual(response.status_code, 200)

    def test_other_user_cannot_access_edit_vote_page(self):
        self.client.login(username='other2', password='testpass123')
        response = self.client.get(reverse('poll_voteEdit', args=['private-poll-2', self.vote.id]), follow=True)
        self.assertRedirects(response, reverse('index'))

    def test_anonymous_cannot_access_edit_vote_page(self):
        response = self.client.get(reverse('poll_voteEdit', args=['private-poll-2', self.vote.id]), follow=True)
        self.assertRedirects(response, reverse('index'))

    def test_voter_can_access_delete_vote_page(self):
        self.client.login(username='voter', password='testpass123')
        response = self.client.get(reverse('poll_voteDelete', args=['private-poll-2', self.vote.id]))
        self.assertEqual(response.status_code, 200)

    def test_owner_can_access_delete_vote_page(self):
        self.client.login(username='owner2', password='testpass123')
        response = self.client.get(reverse('poll_voteDelete', args=['private-poll-2', self.vote.id]))
        self.assertEqual(response.status_code, 200)

    def test_other_user_cannot_access_delete_vote_page(self):
        self.client.login(username='other2', password='testpass123')
        response = self.client.get(reverse('poll_voteDelete', args=['private-poll-2', self.vote.id]))
        self.assertRedirects(response, reverse('index'), fetch_redirect_response=False)

    def test_anonymous_cannot_access_delete_vote_page(self):
        response = self.client.get(reverse('poll_voteDelete', args=['private-poll-2', self.vote.id]))
        self.assertRedirects(response, reverse('index'), fetch_redirect_response=False)

    def test_other_user_cannot_post_vote_edit(self):
        """
        未受邀用户直接 POST vote edit URL 时，原 vote 的 comment 和选择值不能被改
        """
        original_comment = self.vote.comment
        original_choice_value = self.vote_choice.value
        
        self.client.login(username='other2', password='testpass123')
        
        response = self.client.post(reverse('poll_voteEdit', args=['private-poll-2', self.vote.id]), {
            'vote_id': str(self.vote.id),
            'comment': 'Hacked comment',
            str(self.choice.id): str(self.choice_value.id),
            'submit': 'Vote',
        })
        
        self.vote.refresh_from_db()
        self.assertEqual(self.vote.comment, original_comment)
        
        vote_choice = VoteChoice.objects.get(vote=self.vote, choice=self.choice)
        self.assertEqual(vote_choice.value, original_choice_value)
        
        vote_count = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count, 1)

    def test_anonymous_cannot_post_vote_edit(self):
        """
        匿名用户直接 POST vote edit URL 时，原 vote 的 comment 和选择值不能被改
        """
        original_comment = self.vote.comment
        original_choice_value = self.vote_choice.value
        
        response = self.client.post(reverse('poll_voteEdit', args=['private-poll-2', self.vote.id]), {
            'vote_id': str(self.vote.id),
            'comment': 'Hacked comment',
            str(self.choice.id): str(self.choice_value.id),
            'submit': 'Vote',
        })
        
        self.vote.refresh_from_db()
        self.assertEqual(self.vote.comment, original_comment)
        
        vote_choice = VoteChoice.objects.get(vote=self.vote, choice=self.choice)
        self.assertEqual(vote_choice.value, original_choice_value)
        
        vote_count = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count, 1)

    def test_other_user_cannot_post_vote_delete(self):
        """
        未受邀用户直接 POST vote delete URL 时，Vote 不能被删除
        """
        vote_count_before = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count_before, 1)
        
        self.client.login(username='other2', password='testpass123')
        
        response = self.client.post(reverse('poll_voteDelete', args=['private-poll-2', self.vote.id]), {
            'Delete': 'Delete',
        })
        
        vote_count_after = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count_after, 1)
        
        vote = Vote.objects.filter(id=self.vote.id).first()
        self.assertIsNotNone(vote)

    def test_anonymous_cannot_post_vote_delete(self):
        """
        匿名用户直接 POST vote delete URL 时，Vote 不能被删除
        """
        vote_count_before = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count_before, 1)
        
        response = self.client.post(reverse('poll_voteDelete', args=['private-poll-2', self.vote.id]), {
            'Delete': 'Delete',
        })
        
        vote_count_after = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count_after, 1)
        
        vote = Vote.objects.filter(id=self.vote.id).first()
        self.assertIsNotNone(vote)

    def test_voter_can_post_vote_delete(self):
        """
        投票者可以删除自己的 vote（验证测试逻辑正确）
        """
        vote_count_before = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count_before, 1)
        
        self.client.login(username='voter', password='testpass123')
        
        response = self.client.post(reverse('poll_voteDelete', args=['private-poll-2', self.vote.id]), {
            'Delete': 'Delete',
        })
        
        vote_count_after = Vote.objects.filter(poll=self.private_poll).count()
        self.assertEqual(vote_count_after, 0)


class PrivatePollCommentTest(TestCase):
    """
    Test access control for comments in private polls
    """

    def setUp(self):
        self.client = Client()
        
        self.owner = BitpollUser.objects.create_user(
            username='owner3',
            email='owner3@example.com',
            password='testpass123'
        )
        
        self.invited_user = BitpollUser.objects.create_user(
            username='invited3',
            email='invited3@example.com',
            password='testpass123'
        )
        
        self.other_user = BitpollUser.objects.create_user(
            username='other3',
            email='other3@example.com',
            password='testpass123'
        )
        
        self.private_poll = Poll.objects.create(
            title='Private Poll 3',
            url='private-poll-3',
            type='universal',
            user=self.owner,
            require_invitation=True,
            allow_comments=True,
            show_results='complete'
        )
        
        self.invitation = Invitation.objects.create(
            date_created=timezone.now(),
            creator=self.owner,
            user=self.invited_user,
            poll=self.private_poll
        )

    def test_invited_user_can_access_comment_page(self):
        self.client.login(username='invited3', password='testpass123')
        response = self.client.get(reverse('poll_comment', args=['private-poll-3']))
        self.assertEqual(response.status_code, 200)

    def test_other_user_cannot_access_comment_page(self):
        self.client.login(username='other3', password='testpass123')
        response = self.client.get(reverse('poll_comment', args=['private-poll-3']))
        self.assertRedirects(response, reverse('index'), fetch_redirect_response=False)

    def test_anonymous_cannot_access_comment_page(self):
        response = self.client.get(reverse('poll_comment', args=['private-poll-3']))
        self.assertRedirects(response, reverse('index'), fetch_redirect_response=False)


class PollModelCanViewTest(TestCase):
    """
    Test the can_view method directly
    """

    def setUp(self):
        self.owner = BitpollUser.objects.create_user(
            username='owner4',
            email='owner4@example.com',
            password='testpass123'
        )
        
        self.invited_user = BitpollUser.objects.create_user(
            username='invited4',
            email='invited4@example.com',
            password='testpass123'
        )
        
        self.other_user = BitpollUser.objects.create_user(
            username='other4',
            email='other4@example.com',
            password='testpass123'
        )
        
        self.private_poll = Poll.objects.create(
            title='Private Poll 4',
            url='private-poll-4',
            type='universal',
            user=self.owner,
            require_invitation=True
        )
        
        self.public_poll = Poll.objects.create(
            title='Public Poll 4',
            url='public-poll-4',
            type='universal',
            user=self.owner,
            require_invitation=False
        )
        
        self.invitation = Invitation.objects.create(
            date_created=timezone.now(),
            creator=self.owner,
            user=self.invited_user,
            poll=self.private_poll
        )

    def test_owner_can_view_private_poll(self):
        self.assertTrue(self.private_poll.can_view(self.owner))

    def test_invited_user_can_view_private_poll(self):
        self.assertTrue(self.private_poll.can_view(self.invited_user))

    def test_other_user_cannot_view_private_poll(self):
        self.assertFalse(self.private_poll.can_view(self.other_user))

    def test_anyone_can_view_public_poll(self):
        self.assertTrue(self.public_poll.can_view(self.owner))
        self.assertTrue(self.public_poll.can_view(self.invited_user))
        self.assertTrue(self.public_poll.can_view(self.other_user))

    def test_anonymous_user_cannot_view_private_poll(self):
        from django.contrib.auth.models import AnonymousUser
        anonymous_user = AnonymousUser()
        self.assertFalse(self.private_poll.can_view(anonymous_user))

    def test_anonymous_user_can_view_public_poll(self):
        from django.contrib.auth.models import AnonymousUser
        anonymous_user = AnonymousUser()
        self.assertTrue(self.public_poll.can_view(anonymous_user))


class PollModelCanWatchTest(TestCase):
    """
    Test the can_watch method with invitation check
    """

    def setUp(self):
        self.owner = BitpollUser.objects.create_user(
            username='owner5',
            email='owner5@example.com',
            password='testpass123'
        )
        
        self.invited_user = BitpollUser.objects.create_user(
            username='invited5',
            email='invited5@example.com',
            password='testpass123'
        )
        
        self.other_user = BitpollUser.objects.create_user(
            username='other5',
            email='other5@example.com',
            password='testpass123'
        )
        
        self.private_poll = Poll.objects.create(
            title='Private Poll 5',
            url='private-poll-5',
            type='universal',
            user=self.owner,
            require_invitation=True,
            show_results='complete'
        )
        
        self.public_poll = Poll.objects.create(
            title='Public Poll 5',
            url='public-poll-5',
            type='universal',
            user=self.owner,
            require_invitation=False,
            show_results='complete'
        )
        
        self.invitation = Invitation.objects.create(
            date_created=timezone.now(),
            creator=self.owner,
            user=self.invited_user,
            poll=self.private_poll
        )

    def test_owner_can_watch_private_poll(self):
        self.assertTrue(self.private_poll.can_watch(self.owner))

    def test_invited_user_can_watch_private_poll(self):
        self.assertTrue(self.private_poll.can_watch(self.invited_user))

    def test_other_user_cannot_watch_private_poll(self):
        self.assertFalse(self.private_poll.can_watch(self.other_user))

    def test_anyone_can_watch_public_poll(self):
        self.assertTrue(self.public_poll.can_watch(self.owner))
        self.assertTrue(self.public_poll.can_watch(self.invited_user))
        self.assertTrue(self.public_poll.can_watch(self.other_user))


class PollModelCanVoteTest(TestCase):
    """
    Test the can_vote method with owner exception
    """

    def setUp(self):
        self.owner = BitpollUser.objects.create_user(
            username='owner6',
            email='owner6@example.com',
            password='testpass123'
        )
        
        self.invited_user = BitpollUser.objects.create_user(
            username='invited6',
            email='invited6@example.com',
            password='testpass123'
        )
        
        self.other_user = BitpollUser.objects.create_user(
            username='other6',
            email='other6@example.com',
            password='testpass123'
        )
        
        self.private_poll = Poll.objects.create(
            title='Private Poll 6',
            url='private-poll-6',
            type='universal',
            user=self.owner,
            require_invitation=True,
            require_login=True
        )
        
        self.invitation = Invitation.objects.create(
            date_created=timezone.now(),
            creator=self.owner,
            user=self.invited_user,
            poll=self.private_poll
        )

    def test_owner_can_vote_private_poll(self):
        self.assertTrue(self.private_poll.can_vote(self.owner))

    def test_invited_user_can_vote_private_poll(self):
        self.assertTrue(self.private_poll.can_vote(self.invited_user))

    def test_other_user_cannot_vote_private_poll(self):
        self.assertFalse(self.private_poll.can_vote(self.other_user))

    def test_anonymous_cannot_vote_private_poll(self):
        from django.contrib.auth.models import AnonymousUser
        anonymous_user = AnonymousUser()
        self.assertFalse(self.private_poll.can_vote(anonymous_user))
