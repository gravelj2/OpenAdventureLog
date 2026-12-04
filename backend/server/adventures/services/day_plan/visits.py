"""Logging a placed record as a visit."""

from __future__ import annotations

import datetime

from django.db import transaction

from .errors import DayPlanError
from .dates import all_day, local_date, projected_date
from .registry import item_kind
from .spans import span_bounds


def _same_title(a, b):
    return (a or '').strip().casefold() == (b or '').strip().casefold()


def _visit_on_dates(location_id, start, end, title=None):
    """
    An existing visit whose dates overlap this stop. The earliest start wins.

    Fork: a titled stop ("Dinner") is a separate event, so it never takes over a visit with a
    different title ("Lunch" the same day). It prefers a visit with its own title, then an
    untitled one.
    """
    from adventures.models import Visit

    best = None
    best_key = None
    for visit in Visit.objects.filter(location_id=location_id):
        visit_start = local_date(visit.start_date, visit.timezone)
        visit_end = local_date(visit.end_date, visit.timezone) or visit_start
        if visit_start is None or visit_end is None:
            continue
        if not (visit_start <= end and visit_end >= start):
            continue
        if title and visit.title and not _same_title(title, visit.title):
            continue
        rank = 0 if (title and _same_title(title, visit.title)) else 1
        key = (rank, visit_start)
        if best_key is None or key < best_key:
            best = visit
            best_key = key
    return best

def log_visited(item, visit_date=None):
    """
    Create one visit for a location placement, or return one that already covers it.

    A visit logged earlier on these dates is linked instead of copied. Uses the
    projected date; ``visit_date`` is required when the trip has no anchor or the
    placement is in Ideas. Both visit bounds are always set.
    """
    from adventures.models import Visit

    if item_kind(item) != 'location':
        raise DayPlanError('Only location stops can be logged as visited.')
    if item.logged_visit_id:
        return item.logged_visit, False

    with transaction.atomic():
        anchor = item.collection.start_date
        start_index, end_index = span_bounds(item)
        start_day = projected_date(anchor, start_index) if start_index else None
        end_day = projected_date(anchor, end_index) if end_index else None
        if visit_date is not None:
            span_days = (end_index - start_index) if start_index else 0
            start_day = visit_date
            end_day = visit_date + datetime.timedelta(days=span_days)
        if start_day is None:
            raise DayPlanError('Choose the date you visited.', code='date_required')

        title = (item.title or '').strip() or None
        existing = _visit_on_dates(item.object_id, start_day, end_day or start_day, title)
        if existing is not None:
            if title and not existing.title:
                existing.title = title
                existing.save(update_fields=['title', 'updated_at'])
            item.logged_visit = existing
            item.save(update_fields=['logged_visit', 'updated_at'])
            return existing, False

        visit = Visit.objects.create(
            location_id=item.object_id,
            title=title,
            start_date=all_day(start_day),
            end_date=all_day(end_day or start_day),
            timezone=item.timezone or None,
        )
        item.logged_visit = visit
        item.save(update_fields=['logged_visit', 'updated_at'])
        return visit, True

def log_day(collection, day, visit_date=None):
    """
    Log every non-optional location stop on ``day`` that has no logged visit.

    Day activities are copied onto the visit when the day has one location stop.
    The day activity stays on the day.
    """
    from adventures.models import CollectionItineraryItem
    from .files import promote_ready_activities

    items = CollectionItineraryItem.objects.filter(
        collection=collection,
        day=day,
        is_optional=False,
        logged_visit__isnull=True,
        content_type__model='location',
    ).select_related('day', 'content_type', 'collection').order_by('order')
    pending_activities = False
    from adventures.models import Activity
    if Activity.objects.filter(day=day, promoted_activity__isnull=True).exists():
        pending_activities = True
    if not items and not pending_activities:
        return []
    if collection.start_date is None and visit_date is None and (items or pending_activities):
        raise DayPlanError('Choose the date you visited.', code='date_required')
    logged = []
    with transaction.atomic():
        for item in items:
            visit, _ = log_visited(item, visit_date)
            logged.append(item)
        promote_ready_activities(day, visit_date)
    return logged


def log_ended_days(now=None):
    """
    Fork: log the stops of every trip day that has ended. The scheduled task calls this.

    A day has ended once its date is before today in the trip's timezone. Each non-optional
    place stop is looked at once (``auto_logged_at``): one without a visit gets one, so a
    visit the user deletes later is not created again. Optional stops stay unlogged. Day
    activities are copied onto the visit as Log day did. Returns the number of visits linked.
    """
    from django.utils import timezone as django_timezone

    from adventures.models import CollectionItineraryDay, CollectionItineraryItem
    from .dates import _tzinfo
    from .files import promote_ready_activities

    now = now or django_timezone.now()
    # No timezone is more than a day ahead of UTC, so this only skips days that cannot have ended.
    latest = now.date()
    days = (
        CollectionItineraryDay.objects.filter(
            index__isnull=False,
            date__lt=latest,
            collection__start_date__isnull=False,
            items__auto_logged_at__isnull=True,
            items__content_type__model='location',
            items__is_optional=False,
        )
        .select_related('collection')
        .distinct()
    )
    logged = 0
    for day in days:
        if day.date >= now.astimezone(_tzinfo(day.collection.timezone)).date():
            continue
        with transaction.atomic():
            items = CollectionItineraryItem.objects.filter(
                day=day,
                auto_logged_at__isnull=True,
                content_type__model='location',
                is_optional=False,
            ).select_related('day', 'content_type', 'collection')
            new_visits = False
            for item in items:
                if not item.logged_visit_id:
                    log_visited(item)
                    new_visits = True
                    logged += 1
                CollectionItineraryItem.objects.filter(pk=item.pk).update(auto_logged_at=now)
            if new_visits:
                promote_ready_activities(day)
    return logged
