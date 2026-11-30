"""Semesters: every event, requirement and points setting belongs to one, and clearance is
computed per semester. Exactly one semester is active; closing it saves each student's final
clearance and makes the next semester active."""
import re

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .activity import record as log_activity, ACTION
from .models import Attendance, ClearanceSetting, Event, Requirement, RequirementCompletion, Semester, User
from .permissions import IsAdmin, is_admin
from .utils import UserRole


def active_semester():
  return Semester.objects.filter(is_active=True).first()


def chosen_semester(request):
  """The semester a list request asks for (?semester=<id>), or the active one."""
  wanted = request.query_params.get("semester") if request is not None else None
  if wanted and wanted != "active":
    return Semester.objects.filter(semester_id=wanted).first()
  return active_semester()


def scope(queryset, request, path="semester"):
  """Limit a queryset to the chosen semester (no filter if there is no semester at all)."""
  semester = chosen_semester(request)
  if semester is None:
    return queryset
  return queryset.filter(**{path: semester})


def is_closed(semester):
  return semester is not None and semester.closed_at is not None


CLOSED_MESSAGE = "This semester is closed, so its records can no longer be changed."


def required_points_for(semester):
  setting = ClearanceSetting.objects.filter(semester=semester).first()
  return setting.required_points if setting else None


def compute_clearance(semester):
  """Each student's requirement points, event points, total, target and cleared status for
  one semester (SRS 1.3)."""
  requirements = list(Requirement.objects.filter(semester=semester))
  events = list(Event.objects.filter(semester=semester))
  fixed = required_points_for(semester)
  done = {}
  for student_id, value in RequirementCompletion.objects.filter(requirement__semester=semester).values_list(
      "student_id", "requirement__point_value"):
    done[student_id] = done.get(student_id, 0) + (value or 0)
  earned = {}
  for student_id, value in Attendance.objects.filter(event__semester=semester).values_list("user_id", "points_awarded"):
    earned[student_id] = earned.get(student_id, 0) + (value or 0)

  rows = []
  for s in User.objects.filter(role=UserRole.STUDENT).order_by("program", "year_level", "section", "last_name", "first_name"):
    if fixed:
      target = fixed
    else:
      target = sum(r.point_value or 0 for r in requirements if r.applies_to(s.program))
      target += sum(e.default_points or 0 for e in events if not e.program_for or s.program in e.program_for)
    r_pts, e_pts = done.get(s.pk, 0), earned.get(s.pk, 0)
    total = r_pts + e_pts
    rows.append({
      "student_id": s.student_id,
      "name": ", ".join(p for p in (s.last_name, " ".join(x for x in (s.first_name, s.middle_name) if x)) if p),
      "program": s.program, "year_level": s.year_level, "section": s.section,
      "requirement_points": r_pts, "event_points": e_pts, "total": total, "target": target,
      "cleared": target > 0 and total >= target,
    })
  return rows


class SemesterSerializer(serializers.ModelSerializer):
  label = serializers.CharField(read_only=True)

  class Meta:
    model = Semester
    fields = ["semester_id", "school_year", "term", "start_date", "end_date", "is_active", "closed_at", "label", "created_at"]
    read_only_fields = ["semester_id", "is_active", "closed_at", "created_at"]

  def validate_school_year(self, value):
    match = re.fullmatch(r"(\d{4})-(\d{4})", value.strip())
    if not match or int(match.group(2)) != int(match.group(1)) + 1:
      raise serializers.ValidationError("Use the form 2026-2027.")
    return value.strip()

  def validate(self, attrs):
    start = attrs.get("start_date", getattr(self.instance, "start_date", None))
    end = attrs.get("end_date", getattr(self.instance, "end_date", None))
    if start and end and end <= start:
      raise serializers.ValidationError({"end_date": ["The end date must be after the start date."]})
    year = attrs.get("school_year", getattr(self.instance, "school_year", None))
    term = attrs.get("term", getattr(self.instance, "term", None))
    same = Semester.objects.filter(school_year=year, term=term)
    if self.instance is not None:
      same = same.exclude(pk=self.instance.pk)
    if same.exists():
      raise serializers.ValidationError({"term": ["This semester already exists."]})
    return attrs


def describe(semester, viewer):
  data = SemesterSerializer(semester).data
  data["events"] = Event.objects.filter(semester=semester).count()
  data["open_events"] = Event.objects.filter(semester=semester, closed_at__isnull=True).count()
  data["requirements"] = Requirement.objects.filter(semester=semester).count()
  if semester.closed_at:
    rows = semester.final_clearance or []
    data["cleared"] = sum(1 for r in rows if r.get("cleared"))
    data["students"] = len(rows)
    if viewer.role == UserRole.STUDENT:
      data["my_result"] = next((r for r in rows if r.get("student_id") == viewer.student_id), None)
  return data


class SemesterListCreateView(APIView):
  """GET: every semester, newest first (a student also sees their own final result).
  POST (admin): plan a new semester; it becomes active when the current one is closed."""
  permission_classes = [IsAuthenticated]

  def get(self, request):
    semesters = Semester.objects.order_by("-start_date")
    return Response([describe(s, request.user) for s in semesters], status=status.HTTP_200_OK)

  def post(self, request):
    if not is_admin(request.user):
      return Response({"detail": "Only administrators can add semesters."}, status=status.HTTP_403_FORBIDDEN)
    serializer = SemesterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    semester = serializer.save()
    if active_semester() is None:  # the very first semester starts right away
      semester.is_active = True
      semester.save(update_fields=["is_active"])
    log_activity(request, request.user, ACTION, "semester.created", semester.label)
    return Response(describe(semester, request.user), status=status.HTTP_201_CREATED)


class SemesterDetailView(APIView):
  """PATCH (admin): change a semester that is not closed. DELETE: remove a planned semester."""
  permission_classes = [IsAdmin]

  def patch(self, request, semester_id):
    semester = get_object_or_404(Semester, semester_id=semester_id)
    if semester.closed_at:
      return Response({"detail": CLOSED_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
    serializer = SemesterSerializer(semester, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(describe(semester, request.user), status=status.HTTP_200_OK)

  def delete(self, request, semester_id):
    semester = get_object_or_404(Semester, semester_id=semester_id)
    if semester.is_active or semester.closed_at:
      return Response({"detail": "Only a planned semester can be removed."}, status=status.HTTP_400_BAD_REQUEST)
    semester.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


class CloseSemesterView(APIView):
  """Closes the active semester and activates the next one: {"next": "<semester id>"}.
  Every event of the semester must be closed first."""
  permission_classes = [IsAdmin]

  def post(self, request, semester_id):
    semester = get_object_or_404(Semester, semester_id=semester_id)
    if not semester.is_active:
      return Response({"detail": "Only the active semester can be closed."}, status=status.HTTP_400_BAD_REQUEST)
    open_events = Event.objects.filter(semester=semester, closed_at__isnull=True).count()
    if open_events:
      return Response(
        {"detail": f"Close every event of this semester first ({open_events} still open or upcoming)."},
        status=status.HTTP_400_BAD_REQUEST,
      )
    following = Semester.objects.filter(semester_id=request.data.get("next")).first()
    if following is None or following.pk == semester.pk or following.closed_at:
      return Response({"next": ["Choose the semester that comes next (add it first if needed)."]},
                      status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
      semester.final_clearance = compute_clearance(semester)
      semester.closed_at = timezone.now()
      semester.is_active = False
      semester.save(update_fields=["final_clearance", "closed_at", "is_active"])
      following.is_active = True
      following.save(update_fields=["is_active"])
      # the running total of event points starts again in the new semester
      User.objects.filter(role=UserRole.STUDENT).update(points=0)
      # the points-needed setting carries over to the new semester
      old = ClearanceSetting.objects.filter(semester=semester).first()
      if old and not ClearanceSetting.objects.filter(semester=following).exists():
        ClearanceSetting.objects.create(semester=following, required_points=old.required_points)
    log_activity(request, request.user, ACTION, "semester.closed", f"{semester.label} -> {following.label}")
    return Response(describe(following, request.user), status=status.HTTP_200_OK)


class SemesterClearanceView(APIView):
  """The clearance list of a semester: the saved final list once closed, live otherwise."""
  permission_classes = [IsAdmin]

  def get(self, request, semester_id):
    semester = get_object_or_404(Semester, semester_id=semester_id)
    rows = semester.final_clearance if semester.closed_at else compute_clearance(semester)
    return Response({"semester": SemesterSerializer(semester).data, "final": bool(semester.closed_at), "rows": rows},
                    status=status.HTTP_200_OK)
