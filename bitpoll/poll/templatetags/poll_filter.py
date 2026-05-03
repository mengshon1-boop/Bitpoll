from numbers import Number

from django import template
from django.core.exceptions import ValidationError

from bitpoll.base.models import BitpollUser
from bitpoll.base.validators import validate_timezone
from bitpoll.poll.models import Poll
from bitpoll.poll.util import PartialDateTime

register = template.Library()

TIMEZONE_SESSION_KEY = 'display_timezone'


def get_display_timezone_from_context(context, poll: Poll) -> str:
    """
    Get the timezone to use for displaying dates/times from template context.
    Priority:
    1. For date-type polls: always UTC
    2. If user is authenticated and poll.use_user_timezone: use user's timezone
    3. If session has timezone selection: use session timezone
    4. Otherwise: use poll's default timezone
    """
    request = context.get('request')
    user = context.get('user')
    
    if poll.type == 'date':
        return 'UTC'
    
    if user and user.is_authenticated and poll.use_user_timezone:
        return user.timezone
    
    if request:
        session_tz = request.session.get(TIMEZONE_SESSION_KEY)
        if session_tz:
            try:
                validate_timezone(session_tz)
                return session_tz
            except ValidationError:
                pass
    
    return poll.timezone_name


@register.filter
def group_title(value):
    if isinstance(value, PartialDateTime):
        return value.format()
    else:
        return value


@register.filter
def percentage(value: Number) -> str:
    if value is not None:
        return '{0:.1f}%'.format(value * 100)
    return 'n/a'


@register.filter
def or_none(value: object) -> object:
    if value:
        return value
    return 'n/a'


@register.filter
def has_voted(poll: Poll, user: BitpollUser) -> bool:
    return poll.has_voted(user)


@register.filter
def get_own_vote_pk(poll: Poll, user: BitpollUser) -> int:
    return poll.get_own_vote(user).pk


@register.filter
def get_tz_name_no_date_utc(poll: Poll, user: BitpollUser) -> str:
    return poll.get_tz_name_no_date_utc(user)


@register.simple_tag(takes_context=True)
def get_display_timezone(context, poll: Poll) -> str:
    """
    Template tag to get the display timezone considering session settings.
    Usage: {% get_display_timezone poll as display_tz %}
    """
    return get_display_timezone_from_context(context, poll)


@register.simple_tag
def is_initial_choice(initial: list, date, time):
    if (date, time) in initial:
        return True

    return False
