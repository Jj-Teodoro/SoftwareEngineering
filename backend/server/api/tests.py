from django.utils import timezone
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from io import StringIO
from django.core.management import call_command
from api.models import User, Event, Attendance, Notification, SubmissionLog, Requirement, RequirementCompletion, ActivityLog, ClearanceSetting
from api.serializers import UserSerializer, EventSerializer, AttendanceSerializer


def make_user(student_id="2024-01072", **overrides):
  data = {
    "first_name": "Jemima Anne Marie",
    "middle_name": "Jurlano",
    "last_name": "Bontia",
    "email": "JemimaBontia@gmail.com",
    "program": "Bachelor of Science in Business Administration",
    "year_level": 1,
    "section": "BSBA-1D",
    "points": 0,
    "role": "student",
  }
  data.update(overrides)
  return User.objects.create_user(student_id=student_id, password="JMC090907", **data)


def staff_user(role="admin"):
  return User.objects.create_user(f"staff-{role}", "StaffPass1", first_name="Staff", last_name=role.title(), role=role)


def authenticated_client(user=None):
  """APIClient logged in as an admin (created on demand)"""
  client = APIClient()
  client.force_authenticate(user=user or staff_user())
  return client


class AuthTest(TestCase):

  def setUp(self):
    self.client = APIClient()
    self.user = make_user("2024-00001")

  def test_obtain_token(self):
    response = self.client.post("/api/token", {"student_id": "2024-00001", "password": "JMC090907"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertIn("access", response.data)
    self.assertIn("refresh", response.data)

  def test_obtain_token_wrong_password(self):
    response = self.client.post("/api/token", {"student_id": "2024-00001", "password": "wrong"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

  def test_refresh_token(self):
    refresh = self.client.post("/api/token", {"student_id": "2024-00001", "password": "JMC090907"}, format="json").data["refresh"]
    response = self.client.post("/api/token/refresh", {"refresh": refresh}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertIn("access", response.data)

  def test_token_grants_access(self):
    access = self.client.post("/api/token", {"student_id": "2024-00001", "password": "JMC090907"}, format="json").data["access"]
    self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    response = self.client.get("/api/user/me")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["student_id"], "2024-00001")

  def test_endpoints_require_authentication(self):
    for url in ["/api/user", "/api/user/me", "/api/user/2024-00001", "/api/event", "/api/attendance", "/api/notification", "/api/log"]:
      self.assertEqual(self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED, url)
    self.assertEqual(self.client.post("/api/user/register", {}, format="json").status_code, status.HTTP_401_UNAUTHORIZED)

  def test_create_superuser(self):
    admin = User.objects.create_superuser("admin-01", "AdminPass1", first_name="A", last_name="B", email="a@b.com")
    self.assertTrue(admin.is_staff)
    self.assertEqual(admin.role, "admin")
    self.assertFalse(self.user.is_staff)


class UserViewTest(TestCase):
  """User Test for View Methods"""

  def setUp(self):
    self.client = authenticated_client()
    self.user = {
      "student_id": "2024-01072",
      "password": "JMC090907",
      "first_name": "Jemima Anne Marie",
      "middle_name": "Jurlano",
      "last_name": "Bontia",
      "email": "JemimaBontia@gmail.com",
      "program": "Bachelor of Science in Business Administration",
      "year_level": 1,
      "section": "BSBA-1D",
      "points": 2,
      "role": "admin"
    }
    self.bulk_user = [{
      "student_id": f"2024-{i:05d}",
      "password": "JMC090907",
      "first_name": f"Employee {i}",
      "middle_name": f"Middle {i}",
      "last_name": f"Last {i}",
      "email": f"employee{i}@gmail.com",
      "program": "Bachelor of Science in Business Administration",
      "year_level": 1 if i % 5 == 0 else i % 5,
      "section": "BSBA-1D",
      "points": 2,
      "role": "admin"
      } for i in range(1, 101)]

  def test_create_user(self):

    response = self.client.post("/api/user/register", self.user, format="json")

    self.assertTrue(
      User.objects.filter(student_id="2024-01072").exists()
    )

    self.assertEqual(response.status_code, 201)
    self.assertEqual(response.data["first_name"], "Jemima Anne Marie")
    self.assertEqual(response.data["middle_name"], "Jurlano")
    self.assertEqual(response.data["last_name"], "Bontia")
    self.assertEqual(response.data["email"], "JemimaBontia@gmail.com")
    self.assertEqual(response.data["program"], "Bachelor of Science in Business Administration")
    self.assertEqual(response.data["year_level"], 1)
    self.assertEqual(response.data["section"], "BSBA-1D")
    self.assertEqual(response.data["points"], 2)
    self.assertEqual(response.data["role"], "admin")
    self.assertTrue(User.objects.get(student_id="2024-01072").check_password("JMC090907"))
    self.assertFalse(User.objects.get(student_id="2024-01072").check_password("JMC090907!!!"))


  def test_create_user_exceed_year(self):
    self.user["year_level"] = 5
    response = self.client.post("/api/user/register", self.user, format="json")

    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(
      response.data["year_level"][0],
      "Year level must not exceed 4"
    )

  def test_create_user_below_year(self):
    self.user["year_level"] = 0

    response = self.client.post("/api/user/register", self.user, format="json")

    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(
      response.data["year_level"][0],
      "Year level must not be below 1"
    )

  def test_create_user_bulk(self):
    response = self.client.post("/api/user/bulk", self.bulk_user, format="json")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(User.objects.filter(role="admin").exclude(student_id="staff-admin").count(), 100)

  def test_delete_user(self):
    self.client.post("/api/user/bulk", self.bulk_user, format="json")
    response = self.client.delete("/api/user/2024-00003")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertFalse(User.objects.filter(student_id="2024-00003").exists())
    self.assertEqual(User.objects.count(), 100)

  def test_patch_user(self):
    self.client.post("/api/user/register", self.user, format="json")
    patch_info = {
      "first_name" : "Emma",
      "year_level" : 3
    }
    response = self.client.patch("/api/user/2024-01072", patch_info)
    user_db = User.objects.get(student_id="2024-01072")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(user_db.first_name, "Emma")
    self.assertEqual(user_db.year_level, 3)

  def test_patch_user_invalid_input(self):
    self.client.post("/api/user/register", self.user, format="json")
    patch_info = {
      "first_name" : "Emma",
      "year_level" : 5
    }
    response = self.client.patch("/api/user/2024-01072", patch_info)
    user_db = User.objects.get(student_id="2024-01072")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(response.data["year_level"][0], "Year level must not exceed 4")
    self.assertEqual(user_db.first_name, "Jemima Anne Marie")

  def test_create_user_bulk_hashes_passwords(self):
    self.client.post("/api/user/bulk", self.bulk_user, format="json")
    user = User.objects.get(student_id="2024-00001")
    self.assertNotEqual(user.password, "JMC090907")
    self.assertTrue(user.check_password("JMC090907"))

  def test_create_user_bulk_rejects_non_list(self):
    response = self.client.post("/api/user/bulk", self.user, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(User.objects.count(), 1)

  def test_create_user_bulk_rejects_duplicate_ids(self):
    response = self.client.post("/api/user/bulk", [self.user, self.user], format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(User.objects.count(), 1)

  def test_create_user_bulk_rejects_invalid_item(self):
    self.bulk_user[10]["year_level"] = 9
    response = self.client.post("/api/user/bulk", self.bulk_user, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(User.objects.count(), 1)

  def test_create_user_bulk_uses_few_queries(self):
    # a big class list must not cost one database query per student
    rows = [
      {"student_id": f"2025-{i:05d}", "first_name": f"First {i}", "last_name": f"Last {i}", "role": "student"}
      for i in range(400)
    ]
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    with CaptureQueriesContext(connection) as queries:
      response = self.client.post("/api/user/bulk", rows, format="json")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(User.objects.filter(student_id__startswith="2025-").count(), 400)
    self.assertLess(len(queries), 20)

  def test_create_user_bulk_reports_existing_ids_per_row(self):
    self.client.post("/api/user/register", self.user, format="json")
    rows = [
      {"student_id": "2025-00001", "first_name": "A", "last_name": "B", "role": "student"},
      {"student_id": self.user["student_id"], "first_name": "C", "last_name": "D", "role": "student"},
      {"student_id": "2025-00003", "first_name": "E", "last_name": "F", "role": "student", "year_level": 9},
    ]
    response = self.client.post("/api/user/bulk", rows, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(set(response.data.keys()), {1, 2})
    self.assertEqual(response.data[1]["student_id"], ["user with this student id already exists."])
    self.assertIn("year_level", response.data[2])
    self.assertFalse(User.objects.filter(student_id="2025-00001").exists())

  def test_password_not_returned(self):
    response = self.client.post("/api/user/register", self.user, format="json")
    self.assertNotIn("password", response.data)

  def test_list_users(self):
    self.client.post("/api/user/bulk", self.bulk_user, format="json")
    response = self.client.get("/api/user")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(len(response.data), 101)

  def test_list_users_filter_by_year_level(self):
    self.client.post("/api/user/bulk", self.bulk_user, format="json")
    response = self.client.get("/api/user", {"year_level": 2})
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(len(response.data), 20)
    self.assertTrue(all(user["year_level"] == 2 for user in response.data))

  def test_list_users_search(self):
    self.client.post("/api/user/bulk", self.bulk_user, format="json")
    response = self.client.get("/api/user", {"search": "Employee 42"})
    self.assertEqual([user["student_id"] for user in response.data], ["2024-00042"])
    response = self.client.get("/api/user", {"search": "2024-0001"})
    self.assertEqual(len(response.data), 10)

  def test_get_user(self):
    self.client.post("/api/user/register", self.user, format="json")
    response = self.client.get("/api/user/2024-01072")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["student_id"], "2024-01072")
    self.assertEqual(response.data["last_name"], "Bontia")

  def test_get_user_not_found(self):
    response = self.client.get("/api/user/0000-00000")
    self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

  def test_delete_user_not_found(self):
    response = self.client.delete("/api/user/0000-00000")
    self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

  def test_patch_user_password_is_hashed(self):
    self.client.post("/api/user/register", self.user, format="json")
    response = self.client.patch("/api/user/2024-01072", {"password": "NewPass123"}, format="json")
    user_db = User.objects.get(student_id="2024-01072")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertTrue(user_db.check_password("NewPass123"))
    self.assertFalse(user_db.check_password("JMC090907"))


class UserSerializerTest(TestCase):

  def test_year_level_bounds(self):
    for year_level, valid in [(0, False), (1, True), (4, True), (5, False)]:
      serializer = UserSerializer(data={
        "student_id": f"2024-0000{year_level}",
        "password": "JMC090907",
        "first_name": "A",
        "last_name": "B",
        "email": "a@b.com",
        "program": "BSIT",
        "year_level": year_level,
        "section": "A",
        "points": 0,
        "role": "student",
      })
      self.assertEqual(serializer.is_valid(), valid, year_level)

  def test_required_fields(self):
    serializer = UserSerializer(data={})
    self.assertFalse(serializer.is_valid())
    self.assertIn("student_id", serializer.errors)
    self.assertIn("first_name", serializer.errors)
    # roster imports come without a login, so a password is optional
    self.assertNotIn("password", serializer.errors)


class EventSerializerTest(TestCase):

  def test_valid_event(self):
    serializer = EventSerializer(data={"title": "Assembly", "program_for": ["BSIT", "BSCS"]})
    self.assertTrue(serializer.is_valid(), serializer.errors)
    self.assertEqual(serializer.validated_data["program_for"], ["BSIT", "BSCS"])

  def test_blank_title(self):
    serializer = EventSerializer(data={"title": "   "})
    self.assertFalse(serializer.is_valid())
    self.assertIn("title", serializer.errors)

  def test_program_for_must_be_list(self):
    serializer = EventSerializer(data={"title": "Assembly", "program_for": "BSIT"})
    self.assertFalse(serializer.is_valid())
    self.assertEqual(serializer.errors["program_for"][0], "The programs for must be type list")

  def test_program_for_items_must_be_strings(self):
    serializer = EventSerializer(data={"title": "Assembly", "program_for": ["BSIT", 3]})
    self.assertFalse(serializer.is_valid())
    self.assertIn("program_for", serializer.errors)

  def test_negative_default_points(self):
    serializer = EventSerializer(data={"title": "Assembly", "default_points": -1})
    self.assertFalse(serializer.is_valid())
    self.assertIn("default_points", serializer.errors)

  def test_read_only_fields_ignored(self):
    serializer = EventSerializer(data={
      "title": "Assembly",
      "event_id": "00000000-0000-0000-0000-000000000000",
    })
    self.assertTrue(serializer.is_valid(), serializer.errors)
    self.assertNotIn("event_id", serializer.validated_data)


class AttendanceSerializerTest(TestCase):

  def setUp(self):
    self.user = make_user()
    self.event = Event.objects.create_event(title="Assembly", date="2026-07-13", default_points=5)

  def test_defaults_points_to_event(self):
    serializer = AttendanceSerializer(data={"user": self.user.pk, "event": str(self.event.pk)})
    self.assertTrue(serializer.is_valid(), serializer.errors)
    attendance = serializer.save()
    self.assertEqual(attendance.points_awarded, 0)  # timed in only: nothing yet

    serializer = AttendanceSerializer(attendance, data={"time_out": timezone.now()}, partial=True)
    self.assertTrue(serializer.is_valid(), serializer.errors)
    self.assertEqual(serializer.save().points_awarded, 5)  # timing out earns the event's points

  def test_requires_user_and_event(self):
    serializer = AttendanceSerializer(data={})
    self.assertFalse(serializer.is_valid())
    self.assertIn("user", serializer.errors)
    self.assertIn("event", serializer.errors)

  def test_negative_points_rejected(self):
    serializer = AttendanceSerializer(data={"user": self.user.pk, "event": str(self.event.pk), "points_awarded": -3})
    self.assertFalse(serializer.is_valid())
    self.assertIn("points_awarded", serializer.errors)


class EventViewTest(TestCase):

  def setUp(self):
    self.user = make_user(role="admin")
    # created_by comes from whoever is signed in
    self.client = authenticated_client(self.user)

    self.event = {
      "title": "General Assembly",
      "description":
      """
        First Semester Assembly of Tech Students

        Venue: ECC
        Attire: Regular Uniform
      """,
      "category": "assembly",
      "date": "2026-07-13",
      "default_points": 10,
      "program_for": ["BSIT", "BSCS"],
      "created_by": self.user.pk,
    }

  def create_event(self, **overrides):
    return self.client.post("/api/event", {**self.event, **overrides}, format="json")

  def test_create_event(self):
    response = self.create_event()
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(Event.objects.count(), 1)
    self.assertEqual(response.data["title"], "General Assembly")
    self.assertEqual(response.data["default_points"], 10)
    self.assertEqual(response.data["program_for"], ["BSIT", "BSCS"])
    self.assertEqual(response.data["created_by"], self.user.pk)
    self.assertIn("event_id", response.data)

  def test_create_event_without_title(self):
    response = self.create_event(title="")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("title", response.data)
    self.assertEqual(Event.objects.count(), 0)

  def test_create_event_invalid_program_for(self):
    response = self.create_event(program_for="BSIT")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("program_for", response.data)

  def test_create_event_bulk(self):
    events = [{**self.event, "title": f"Event {i}"} for i in range(5)]
    response = self.client.post("/api/event", events, format="json")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(Event.objects.count(), 5)

  def test_list_events(self):
    self.create_event()
    self.create_event(title="Seminar", category="seminar")
    response = self.client.get("/api/event")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(len(response.data), 2)

  def test_list_events_filter_by_category(self):
    self.create_event()
    self.create_event(title="Seminar", category="seminar")
    response = self.client.get("/api/event", {"category": "seminar"})
    self.assertEqual(len(response.data), 1)
    self.assertEqual(response.data[0]["title"], "Seminar")

  def test_retrieve_event(self):
    event_id = self.create_event().data["event_id"]
    response = self.client.get(f"/api/event/{event_id}")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["title"], "General Assembly")

  def test_retrieve_event_not_found(self):
    response = self.client.get("/api/event/00000000-0000-0000-0000-000000000000")
    self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

  def test_patch_event(self):
    event_id = self.create_event().data["event_id"]
    response = self.client.patch(f"/api/event/{event_id}", {"title": "Renamed", "default_points": 3}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    event = Event.objects.get(event_id=event_id)
    self.assertEqual(event.title, "Renamed")
    self.assertEqual(event.default_points, 3)

  def test_delete_event(self):
    event_id = self.create_event().data["event_id"]
    response = self.client.delete(f"/api/event/{event_id}")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
    self.assertEqual(Event.objects.count(), 0)

  def test_event_str(self):
    event_id = self.create_event().data["event_id"]
    event = Event.objects.get(event_id=event_id)
    self.assertEqual(str(event), "General Assembly by Jemima Anne Marie Bontia")
    self.assertEqual(str(Event(title="Orphan")), "Orphan")


class AttendanceViewTest(TestCase):

  def setUp(self):
    self.client = authenticated_client()
    self.student = make_user("2024-00001", points=0)
    self.other_student = make_user("2024-00002", points=0)
    self.scanner = make_user("2024-00003", role="scanner")
    self.event = Event.objects.create_event(title="Assembly", date="2026-07-13", default_points=10)
    self.other_event = Event.objects.create_event(title="Seminar", date="2026-07-14", default_points=4)

  def record(self, user=None, event=None, **extra):
    data = {
      "user": (user or self.student).pk,
      "event": str((event or self.event).pk),
      "scanned_by": self.scanner.pk,
      **extra,
    }
    return self.client.post("/api/attendance", data, format="json")

  def points(self, user):
    user.refresh_from_db()
    return user.points

  def test_record_attendance_uses_default_points(self):
    response = self.record()
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(response.data["points_awarded"], 0)  # timed in only
    self.assertEqual(response.data["scanned_by"], self.scanner.pk)
    self.assertEqual(self.points(self.student), 0)

    attendance_id = response.data["attendance_id"]
    response = self.client.patch(f"/api/attendance/{attendance_id}", {"time_out": timezone.now().isoformat()}, format="json")
    self.assertEqual(response.data["points_awarded"], 10)
    self.assertEqual(self.points(self.student), 10)

  def test_record_attendance_custom_points(self):
    response = self.record(points_awarded=25)
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(response.data["points_awarded"], 25)
    self.assertEqual(self.points(self.student), 25)

  def test_record_attendance_zero_points_kept(self):
    response = self.record(points_awarded=0)
    self.assertEqual(response.data["points_awarded"], 0)
    self.assertEqual(self.points(self.student), 0)

  def test_duplicate_attendance_rejected(self):
    self.record()
    response = self.record()
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(Attendance.objects.count(), 1)
    self.assertEqual(self.points(self.student), 0)

  def test_attendance_unknown_event(self):
    response = self.client.post("/api/attendance", {
      "user": self.student.pk,
      "event": "00000000-0000-0000-0000-000000000000",
    }, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("event", response.data)

  def test_list_attendance_filters(self):
    self.record()
    self.record(event=self.other_event)
    self.record(user=self.other_student)

    self.assertEqual(len(self.client.get("/api/attendance").data), 3)
    self.assertEqual(len(self.client.get("/api/attendance", {"event": str(self.event.pk)}).data), 2)
    self.assertEqual(len(self.client.get("/api/attendance", {"user": self.student.pk}).data), 2)
    self.assertEqual(len(self.client.get("/api/attendance", {
      "user": self.other_student.pk,
      "event": str(self.event.pk),
    }).data), 1)

  def test_retrieve_attendance(self):
    attendance_id = self.record().data["attendance_id"]
    response = self.client.get(f"/api/attendance/{attendance_id}")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["user"], self.student.pk)

  def test_patch_attendance_adjusts_points(self):
    attendance_id = self.record().data["attendance_id"]
    response = self.client.patch(f"/api/attendance/{attendance_id}", {"points_awarded": 3}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(self.points(self.student), 3)

  def test_patch_attendance_change_user_moves_points(self):
    attendance_id = self.record().data["attendance_id"]
    self.client.patch(f"/api/attendance/{attendance_id}", {"time_out": timezone.now().isoformat()}, format="json")
    self.assertEqual(self.points(self.student), 10)
    response = self.client.patch(f"/api/attendance/{attendance_id}", {"user": self.other_student.pk}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(self.points(self.student), 0)
    self.assertEqual(self.points(self.other_student), 10)

  def test_patch_attendance_into_duplicate_rejected(self):
    self.record()
    attendance_id = self.record(event=self.other_event).data["attendance_id"]
    response = self.client.patch(f"/api/attendance/{attendance_id}", {"event": str(self.event.pk)}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

  def test_delete_attendance_removes_points(self):
    attendance_id = self.record().data["attendance_id"]
    response = self.client.delete(f"/api/attendance/{attendance_id}")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
    self.assertEqual(Attendance.objects.count(), 0)
    self.assertEqual(self.points(self.student), 0)


class NotificationViewTest(TestCase):

  def setUp(self):
    self.client = authenticated_client()
    self.user = make_user("2024-00001")
    self.other_user = make_user("2024-00002")

  def notify(self, user=None, **extra):
    data = {"user": (user or self.user).pk, "message": "Assembly tomorrow", **extra}
    return self.client.post("/api/notification", data, format="json")

  def test_create_notification(self):
    response = self.notify(notification_type="SYSTEM")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(response.data["notification_type"], "SYSTEM")
    self.assertFalse(response.data["read_status"])

  def test_create_notification_default_type(self):
    response = self.notify()
    self.assertEqual(response.data["notification_type"], "REMINDER")

  def test_create_notification_invalid_type(self):
    response = self.notify(notification_type="SPAM")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("notification_type", response.data)

  def test_create_notification_blank_message(self):
    response = self.notify(message="  ")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("message", response.data)

  def test_list_notifications_filters(self):
    self.notify()
    self.notify(read_status=True)
    self.notify(user=self.other_user)

    self.assertEqual(len(self.client.get("/api/notification").data), 3)
    self.assertEqual(len(self.client.get("/api/notification", {"user": self.user.pk}).data), 2)
    self.assertEqual(len(self.client.get("/api/notification", {"user": self.user.pk, "read_status": "false"}).data), 1)

  def test_mark_notification_read(self):
    notification_id = self.notify().data["notification_id"]
    response = self.client.patch(f"/api/notification/{notification_id}", {"read_status": True}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertTrue(Notification.objects.get(notification_id=notification_id).read_status)

  def test_mark_all_notifications_read(self):
    self.notify()
    self.notify()
    self.notify(user=self.other_user)
    response = self.client.post(f"/api/user/{self.user.pk}/notifications/read")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(Notification.objects.filter(user=self.user, read_status=False).count(), 0)
    self.assertEqual(Notification.objects.filter(user=self.other_user, read_status=False).count(), 1)

  def test_mark_all_notifications_read_unknown_user(self):
    response = self.client.post("/api/user/0000-00000/notifications/read")
    self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

  def test_delete_notification(self):
    notification_id = self.notify().data["notification_id"]
    response = self.client.delete(f"/api/notification/{notification_id}")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
    self.assertEqual(Notification.objects.count(), 0)

  def test_notification_manager(self):
    notification = Notification.objects.create_notification("Hello", user=self.user)
    self.assertEqual(notification.message, "Hello")
    with self.assertRaises(ValueError):
      Notification.objects.create_notification("")


class SubmissionLogViewTest(TestCase):

  def setUp(self):
    self.client = authenticated_client()
    self.student = make_user("2024-00001")
    self.admin = make_user("2024-00002", role="admin")
    event = Event.objects.create_event(title="Assembly", date="2026-07-13", default_points=10)
    self.attendance = Attendance.objects.create(user=self.student, event=event, points_awarded=10)

  def log(self, **extra):
    data = {
      "activity": str(self.attendance.pk),
      "admin": self.admin.pk,
      "action": "APPROVED",
      "remarks": "Looks good",
      **extra,
    }
    return self.client.post("/api/log", data, format="json")

  def test_create_log(self):
    response = self.log()
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(response.data["action"], "APPROVED")
    self.assertEqual(response.data["admin"], self.admin.pk)
    self.assertIn("timestamp", response.data)

  def test_create_log_invalid_action(self):
    response = self.log(action="DELETED")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("action", response.data)

  def test_list_logs_filters(self):
    self.log()
    self.log(action="REJECTED")
    self.assertEqual(len(self.client.get("/api/log").data), 2)
    self.assertEqual(len(self.client.get("/api/log", {"action": "REJECTED"}).data), 1)
    self.assertEqual(len(self.client.get("/api/log", {"activity": str(self.attendance.pk)}).data), 2)

  def test_patch_log(self):
    log_id = self.log().data["log_id"]
    response = self.client.patch(f"/api/log/{log_id}", {"remarks": "Updated"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(SubmissionLog.objects.get(log_id=log_id).remarks, "Updated")

  def test_delete_log(self):
    log_id = self.log().data["log_id"]
    response = self.client.delete(f"/api/log/{log_id}")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
    self.assertEqual(SubmissionLog.objects.count(), 0)


class LoginViewTest(TestCase):

  def setUp(self):
    self.client = APIClient()
    self.student = make_user("2024-00001", email="Student@School.edu")
    self.scanner = staff_user("scanner")

  def login(self, identifier, password, portal):
    return self.client.post("/api/auth/login", {"identifier": identifier, "password": password, "portal": portal}, format="json")

  def test_student_logs_in_with_student_number(self):
    response = self.login("2024-00001", "JMC090907", "student")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["user"]["student_id"], "2024-00001")
    self.assertIn("access", response.data)
    # the response already carries this sign-in (shown on the Settings pages)
    self.assertIsNotNone(response.data["user"]["last_login"])

  def test_student_cannot_log_in_with_email(self):
    self.assertEqual(self.login("student@school.edu", "JMC090907", "student").status_code, status.HTTP_401_UNAUTHORIZED)

  def test_staff_logs_in_with_username(self):
    response = self.login("STAFF-SCANNER", "StaffPass1", "staff")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["user"]["role"], "scanner")

  def test_portals_are_separate(self):
    self.assertEqual(self.login("2024-00001", "JMC090907", "staff").status_code, status.HTTP_401_UNAUTHORIZED)
    self.assertEqual(self.login("staff-scanner", "StaffPass1", "student").status_code, status.HTTP_401_UNAUTHORIZED)

  def test_wrong_password(self):
    self.assertEqual(self.login("2024-00001", "nope", "student").status_code, status.HTTP_401_UNAUTHORIZED)

  def test_student_without_account_cannot_log_in(self):
    User.objects.create_user("2024-00002", None, first_name="No", last_name="Login", email="none@school.edu")
    self.assertEqual(self.login("2024-00002", "anything", "student").status_code, status.HTTP_401_UNAUTHORIZED)

  def test_refresh_token_of_deleted_user_is_rejected(self):
    refresh = self.login("2024-00001", "JMC090907", "student").data["refresh"]
    self.student.delete()
    response = APIClient().post("/api/token/refresh", {"refresh": refresh}, format="json")
    self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class RolePermissionTest(TestCase):

  def setUp(self):
    self.student = make_user("2024-00001")
    self.client = authenticated_client(self.student)
    self.scanner_client = authenticated_client(staff_user("scanner"))

  def test_student_cannot_manage_roster(self):
    self.assertEqual(self.client.get("/api/user").status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(self.client.get("/api/user/2024-00001").status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(self.client.delete("/api/user/2024-00001").status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(self.client.post("/api/user/register", {}, format="json").status_code, status.HTTP_403_FORBIDDEN)

  def test_student_can_read_but_not_write_events(self):
    self.assertEqual(self.client.get("/api/event").status_code, status.HTTP_200_OK)
    response = self.client.post("/api/event", {"title": "Party", "date": "2026-07-13"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

  def test_scanner_cannot_manage_events_or_edit_students(self):
    response = self.scanner_client.post("/api/event", {"title": "Party", "date": "2026-07-13"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    event = Event.objects.create_event(title="Assembly", date="2026-07-13")
    self.assertEqual(self.scanner_client.get("/api/event").status_code, status.HTTP_200_OK)
    self.assertEqual(self.scanner_client.patch(f"/api/event/{event.pk}", {"title": "X"}, format="json").status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(self.scanner_client.delete(f"/api/event/{event.pk}").status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(self.scanner_client.post(f"/api/event/{event.pk}/announce", {"kind": "new"}, format="json").status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(self.scanner_client.get("/api/user").status_code, status.HTTP_200_OK)
    response = self.scanner_client.patch("/api/user/2024-00001", {"first_name": "X"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

  def test_student_sees_only_own_attendance_and_notifications(self):
    other = make_user("2024-00002")
    event = Event.objects.create_event(title="Assembly", date="2026-07-13")
    Attendance.objects.create(user=self.student, event=event)
    Attendance.objects.create(user=other, event=event)
    Notification.objects.create_notification("Mine", user=self.student)
    Notification.objects.create_notification("Theirs", user=other)

    attendance = self.client.get("/api/attendance", {"user": other.pk}).data
    self.assertEqual([a["user"] for a in attendance], [self.student.pk])
    notifications = self.client.get("/api/notification").data
    self.assertEqual([n["message"] for n in notifications], ["Mine"])

  def test_student_can_only_mark_own_notification_read(self):
    mine = Notification.objects.create_notification("Mine", user=self.student)
    theirs = Notification.objects.create_notification("Theirs", user=make_user("2024-00002"))

    response = self.client.patch(f"/api/notification/{mine.pk}", {"read_status": True}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    response = self.client.patch(f"/api/notification/{mine.pk}", {"message": "edited"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    response = self.client.patch(f"/api/notification/{theirs.pk}", {"read_status": True}, format="json")
    self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class CurrentUserTest(TestCase):

  def setUp(self):
    self.student = make_user("2024-00001")
    self.client = authenticated_client(self.student)

  def test_update_own_profile_only_changes_profile_fields(self):
    response = self.client.patch("/api/user/me", {
      "bio": "Hello", "hobbies": ["Coding"], "talent": "Singing", "role": "admin", "points": 999,
    }, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.student.refresh_from_db()
    self.assertEqual(self.student.bio, "Hello")
    self.assertEqual(self.student.hobbies, ["Coding"])
    self.assertEqual(self.student.role, "student")
    self.assertEqual(self.student.points, 0)

  def test_photo_size_limit(self):
    response = self.client.patch("/api/user/me", {"photo": "x" * 200_001}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

  def test_change_password_clears_temp_password(self):
    self.student.must_change_password = True
    self.student.temp_password = "JMC090907"
    self.student.save()

    response = self.client.post("/api/user/me/password", {"current_password": "JMC090907", "new_password": "BrandNew123"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.student.refresh_from_db()
    self.assertTrue(self.student.check_password("BrandNew123"))
    self.assertFalse(self.student.must_change_password)
    self.assertEqual(self.student.temp_password, "")

  def test_change_password_wrong_current(self):
    response = self.client.post("/api/user/me/password", {"current_password": "bad", "new_password": "BrandNew123"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("current_password", response.data)

  def test_presence_heartbeat(self):
    response = self.client.post("/api/user/me/presence", {"online": True}, format="json")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
    self.student.refresh_from_db()
    self.assertTrue(self.student.online)
    self.assertIsNotNone(self.student.last_seen)
    self.client.post("/api/user/me/presence", {"online": False}, format="json")
    self.student.refresh_from_db()
    self.assertFalse(self.student.online)


class AccountProvisioningTest(TestCase):

  def setUp(self):
    self.client = authenticated_client()
    self.student = User.objects.create_user("2024-00001", None, first_name="A", last_name="B", email="a@school.edu")

  def test_issue_temp_password(self):
    self.assertFalse(self.client.get("/api/user/2024-00001").data["has_account"])
    response = self.client.post("/api/user/2024-00001/account")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    temp_password = response.data["temp_password"]

    self.student.refresh_from_db()
    self.assertTrue(self.student.check_password(temp_password))
    self.assertTrue(self.student.must_change_password)
    self.assertTrue(self.client.get("/api/user/2024-00001").data["has_account"])
    self.assertEqual(self.client.get("/api/user/2024-00001/account").data["temp_password"], temp_password)
    self.assertNotIn("temp_password", self.client.get("/api/user/2024-00001").data)

  def test_reissue_replaces_password(self):
    first = self.client.post("/api/user/2024-00001/account").data["temp_password"]
    second = self.client.post("/api/user/2024-00001/account").data["temp_password"]
    self.student.refresh_from_db()
    self.assertFalse(self.student.check_password(first))
    self.assertTrue(self.student.check_password(second))

  def test_works_without_email(self):
    User.objects.filter(pk="2024-00001").update(email="")
    response = self.client.post("/api/user/2024-00001/account")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["student_id"], "2024-00001")

  def test_temp_password_hidden_after_student_changes_it(self):
    self.client.post("/api/user/2024-00001/account")
    User.objects.filter(pk="2024-00001").update(must_change_password=False, temp_password="")
    self.assertIsNone(self.client.get("/api/user/2024-00001/account").data["temp_password"])

  def test_only_admin_can_issue(self):
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(scanner.post("/api/user/2024-00001/account").status_code, status.HTTP_403_FORBIDDEN)

  def test_password_request_flow(self):
    anonymous = APIClient()
    response = anonymous.post("/api/auth/password-request", {"student_id": "2024-00001"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertIsNotNone(self.client.get("/api/user/2024-00001").data["password_requested_at"])

    # unknown IDs get the same answer, so the endpoint can't be used to probe the roster
    response = anonymous.post("/api/auth/password-request", {"student_id": "9999-99999"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)

    self.client.post("/api/user/2024-00001/account")
    self.assertIsNone(self.client.get("/api/user/2024-00001").data["password_requested_at"])

  def test_dismiss_password_request(self):
    User.objects.filter(pk="2024-00001").update(password_requested_at="2026-01-01T00:00:00Z")
    response = self.client.delete("/api/user/2024-00001/password-request")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
    self.assertIsNone(User.objects.get(pk="2024-00001").password_requested_at)

  def test_bulk_delete_removes_related_records(self):
    event = Event.objects.create_event(title="Assembly", date="2026-07-13")
    Attendance.objects.create(user=self.student, event=event)
    make_user("2024-00002")
    response = self.client.post("/api/user/bulk-delete", {"student_ids": ["2024-00001", "2024-00002"]}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertFalse(User.objects.filter(pk__in=["2024-00001", "2024-00002"]).exists())
    self.assertEqual(Attendance.objects.count(), 0)


class ScanAndAnnounceTest(TestCase):

  def setUp(self):
    self.scanner = staff_user("scanner")
    self.client = authenticated_client(self.scanner)
    self.cpe = make_user("2024-00001", program="BS Computer Engineering")
    self.cs = make_user("2024-00002", program="BS Computer Science")
    self.event = Event.objects.create_event(title="Assembly", date="2026-07-13", default_points=7)

  def scan(self, student):
    return self.client.post("/api/attendance/scan", {"event": str(self.event.pk), "user": student.pk}, format="json")

  def test_scan_in_out_already(self):
    first = self.scan(self.cpe)
    self.assertEqual(first.data["action"], "in")
    self.assertEqual(first.data["record"]["points_awarded"], 0)  # no points until time out
    self.cpe.refresh_from_db()
    self.assertEqual(self.cpe.points, 0)
    self.assertEqual(first.data["record"]["scanned_by"], self.scanner.pk)
    self.assertIsNone(first.data["record"]["time_out"])

    second = self.scan(self.cpe)
    self.assertEqual(second.data["action"], "out")
    self.assertIsNotNone(second.data["record"]["time_out"])
    self.assertEqual(second.data["record"]["points_awarded"], 7)

    self.assertEqual(self.scan(self.cpe).data["action"], "already")
    self.assertEqual(Attendance.objects.count(), 1)
    self.cpe.refresh_from_db()
    self.assertEqual(self.cpe.points, 7)

  def test_scan_unknown_student(self):
    response = self.client.post("/api/attendance/scan", {"event": str(self.event.pk), "user": "nope"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

  def test_announce_to_everyone(self):
    response = authenticated_client().post(f"/api/event/{self.event.pk}/announce", {"kind": "new"}, format="json")
    self.assertEqual(response.data["notified"], 2)
    notification = Notification.objects.filter(user=self.cpe).get()
    self.assertEqual(notification.kind, "new")
    self.assertEqual(notification.event, self.event)
    self.event.refresh_from_db()
    self.assertIsNotNone(self.event.last_notified_at)

  def test_announce_only_to_program(self):
    Event.objects.filter(pk=self.event.pk).update(program_for=["BS Computer Science"])
    response = authenticated_client().post(f"/api/event/{self.event.pk}/announce", {"kind": "reminder", "message": "Tomorrow!"}, format="json")
    self.assertEqual(response.data["notified"], 1)
    self.assertEqual(Notification.objects.get().user, self.cs)
    self.assertEqual(Notification.objects.get().message, "Tomorrow!")

  def test_announce_invalid_kind(self):
    response = authenticated_client().post(f"/api/event/{self.event.pk}/announce", {"kind": "spam"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

  def test_notification_includes_event_date(self):
    authenticated_client().post(f"/api/event/{self.event.pk}/announce", {"kind": "new"}, format="json")
    data = authenticated_client(self.cpe).get("/api/notification").data[0]
    self.assertEqual(data["event_date"], "2026-07-13")
    self.assertEqual(data["event"], self.event.pk)

  def test_deleting_event_takes_back_points(self):
    self.scan(self.cpe)
    admin = authenticated_client()
    self.assertEqual(admin.delete(f"/api/event/{self.event.pk}").status_code, status.HTTP_204_NO_CONTENT)
    self.cpe.refresh_from_db()
    self.assertEqual(self.cpe.points, 0)


class RequirementTest(TestCase):

  def setUp(self):
    self.client = authenticated_client()
    self.student = make_user("2024-00001")

  def create(self, **data):
    return self.client.post("/api/requirement", {"title": "Lanyard", "point_value": 10, **data}, format="json")

  def toggle(self, requirement_id):
    return self.client.post("/api/requirement/completion/toggle", {"student": "2024-00001", "requirement": requirement_id}, format="json")

  def test_create_and_list(self):
    response = self.create(program_filter="BS Computer Science")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(response.data["program_filter"], "BS Computer Science")
    self.assertEqual(len(authenticated_client(self.student).get("/api/requirement").data), 1)

  def test_duplicate_title_rejected(self):
    self.create()
    response = self.create(title="lanyard")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("title", response.data)

  def test_rename_to_own_title_allowed(self):
    requirement_id = self.create().data["requirement_id"]
    response = self.client.patch(f"/api/requirement/{requirement_id}", {"title": "Lanyard", "point_value": 5}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)

  def test_student_cannot_create(self):
    response = authenticated_client(self.student).post("/api/requirement", {"title": "X"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

  def test_toggle_completion(self):
    requirement_id = self.create().data["requirement_id"]

    self.assertTrue(self.toggle(requirement_id).data["completed"])
    student_view = authenticated_client(self.student).get("/api/requirement/completion").data
    self.assertEqual([str(c["requirement"]) for c in student_view], [requirement_id])

    self.assertFalse(self.toggle(requirement_id).data["completed"])
    self.assertEqual(RequirementCompletion.objects.count(), 0)

  def test_deleting_requirement_removes_completions(self):
    requirement_id = self.create().data["requirement_id"]
    self.toggle(requirement_id)
    self.client.delete(f"/api/requirement/{requirement_id}")
    self.assertEqual(RequirementCompletion.objects.count(), 0)

  def test_hobbies(self):
    self.assertEqual(self.client.post("/api/hobby", {"label": "Chess"}, format="json").status_code, status.HTTP_201_CREATED)
    labels = [h["label"] for h in authenticated_client(self.student).get("/api/hobby").data]
    self.assertEqual(labels, ["Chess"])


class SeedCommandTest(TestCase):

  def test_seed_is_idempotent(self):
    call_command("seed_oasis", stdout=StringIO())
    call_command("seed_oasis", stdout=StringIO())
    self.assertEqual(User.objects.filter(role="admin").count(), 1)
    self.assertEqual(User.objects.filter(role="student").count(), 6)
    self.assertFalse(User.objects.get(pk="2024-02333").has_usable_password())
    self.assertEqual(Requirement.objects.count(), 3)
    self.assertEqual(Event.objects.count(), 1)


class StaffAccountsTest(TestCase):

  def setUp(self):
    self.admin = staff_user("admin")
    self.client = authenticated_client(self.admin)

  def create(self, **data):
    return self.client.post("/api/staff", {"name": "Juan Dela Cruz", "username": "juan.scanner", **data}, format="json")

  def test_create_scanner(self):
    response = self.create()
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    scanner = User.objects.get(pk="juan.scanner")
    self.assertEqual(scanner.role, "scanner")
    self.assertEqual(scanner.first_name, "Juan Dela Cruz")
    self.assertTrue(scanner.must_change_password)
    self.assertTrue(scanner.check_password(response.data["temp_password"]))

  def test_create_admin(self):
    response = self.create(username="maria.admin", role="admin")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    self.assertEqual(response.data["role"], "admin")
    new_admin = User.objects.get(pk="maria.admin")
    self.assertEqual(new_admin.role, "admin")
    self.assertTrue(new_admin.must_change_password)
    # the new admin can sign in on the admin portal with the temporary password
    login = APIClient().post("/api/auth/login", {
      "identifier": "maria.admin", "password": response.data["temp_password"], "portal": "admin",
    }, format="json")
    self.assertEqual(login.status_code, status.HTTP_200_OK)

  def test_role_must_be_staff(self):
    self.assertEqual(self.create(role="student").status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(self.create(role="superuser").status_code, status.HTTP_400_BAD_REQUEST)

  def test_admin_can_reset_and_remove_another_admin(self):
    other = staff_user("scanner")
    User.objects.filter(pk=other.pk).update(role="admin")
    self.assertEqual(self.client.post(f"/api/user/{other.pk}/account").status_code, status.HTTP_200_OK)
    self.assertEqual(self.client.delete(f"/api/user/{other.pk}").status_code, status.HTTP_200_OK)

  def test_username_rules(self):
    self.assertEqual(self.create(username="ab").status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(self.create(username="has space").status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(self.create(name=" ").status_code, status.HTTP_400_BAD_REQUEST)

  def test_username_cannot_reuse_an_existing_login(self):
    make_user("2024-00001")
    self.assertEqual(self.create(username="2024-00001").status_code, status.HTTP_400_BAD_REQUEST)
    self.create()
    self.assertEqual(self.create(username="JUAN.SCANNER").status_code, status.HTTP_400_BAD_REQUEST)

  def test_list_staff_only(self):
    self.create()
    make_user("2024-00001")
    usernames = sorted(u["student_id"] for u in self.client.get("/api/staff").data)
    self.assertEqual(usernames, ["juan.scanner", "staff-admin"])

  def test_scanners_cannot_manage_staff(self):
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(scanner.get("/api/staff").status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(scanner.post("/api/staff", {}, format="json").status_code, status.HTTP_403_FORBIDDEN)

  def test_admin_cannot_delete_self(self):
    response = self.client.delete(f"/api/user/{self.admin.pk}")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

  def test_staff_presence_reports_location(self):
    scanner = staff_user("scanner")
    authenticated_client(scanner).post("/api/user/me/presence", {
      "online": True, "app": "scanner", "page": "Kiosk", "event": "Assembly", "device": "Chrome · Windows · Computer",
    }, format="json")
    scanner.refresh_from_db()
    self.assertEqual(scanner.presence_info["page"], "Kiosk")
    self.assertEqual(scanner.presence_info["event"], "Assembly")

  def test_student_presence_has_no_location(self):
    student = make_user("2024-00001")
    authenticated_client(student).post("/api/user/me/presence", {"online": True, "page": "x"}, format="json")
    student.refresh_from_db()
    self.assertEqual(student.presence_info, {})

  def test_staff_can_request_new_password(self):
    staff_user("scanner")
    APIClient().post("/api/auth/password-request", {"student_id": "STAFF-SCANNER"}, format="json")
    self.assertIsNotNone(User.objects.get(pk="staff-scanner").password_requested_at)

  def test_admin_portal_accepts_admins_only(self):
    staff_user("scanner")
    login = lambda username, portal: APIClient().post(
      "/api/auth/login", {"identifier": username, "password": "StaffPass1", "portal": portal}, format="json"
    ).status_code
    self.assertEqual(login("staff-scanner", "admin"), status.HTTP_401_UNAUTHORIZED)
    self.assertEqual(login("staff-scanner", "scanner"), status.HTTP_200_OK)
    self.assertEqual(login("staff-admin", "admin"), status.HTTP_200_OK)
    self.assertEqual(login("staff-admin", "scanner"), status.HTTP_200_OK)

  def test_create_admin_with_student_details(self):
    response = self.client.post("/api/staff", {
      "role": "admin", "student_id": "2024-09999", "last_name": "REYES", "first_name": "ANA", "middle_name": "B.",
      "program": "BS Computer Science", "year_level": 4, "section": "BSCS-4A",
      "email": "ana.reyes@dyci.edu.ph", "contact_number": "0917-000-0000", "address": "Bulacan",
    }, format="json")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    admin = User.objects.get(pk="2024-09999")
    self.assertEqual((admin.role, admin.last_name, admin.first_name, admin.program), ("admin", "REYES", "ANA", "BS Computer Science"))
    self.assertEqual((admin.year_level, admin.email), (4, "ana.reyes@dyci.edu.ph"))
    self.assertTrue(admin.must_change_password)
    self.assertTrue(admin.check_password(response.data["temp_password"]))

  def test_create_scanner_with_student_details(self):
    response = self.client.post("/api/staff", {
      "role": "scanner", "student_id": "2024-08888", "last_name": "CRUZ", "first_name": "JUAN",
      "program": "BS Information Technology", "year_level": 2, "section": "BSIT-2B", "email": "juan.cruz@dyci.edu.ph",
    }, format="json")
    self.assertEqual(response.status_code, status.HTTP_201_CREATED)
    scanner = User.objects.get(pk="2024-08888")
    self.assertEqual((scanner.role, scanner.last_name, scanner.section), ("scanner", "CRUZ", "BSIT-2B"))
    self.assertTrue(scanner.must_change_password)

  def test_admin_details_are_validated_like_a_student(self):
    base = {"role": "admin", "student_id": "2024-09998", "last_name": "REYES", "first_name": "ANA"}
    self.assertEqual(self.client.post("/api/staff", {**base, "email": "not-an-email"}, format="json").status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(self.client.post("/api/staff", {**base, "year_level": 9}, format="json").status_code, status.HTTP_400_BAD_REQUEST)
    self.assertFalse(User.objects.filter(pk="2024-09998").exists())


class SessionExpiryTest(TestCase):

  def setUp(self):
    self.student = make_user("2024-00001")

  def login(self):
    return APIClient().post("/api/auth/login", {"identifier": "2024-00001", "password": "JMC090907", "portal": "student"}, format="json").data

  def refresh(self, token):
    return APIClient().post("/api/token/refresh", {"refresh": token}, format="json")

  def test_tokens_have_expiry(self):
    from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
    tokens = self.login()
    access, refresh = AccessToken(tokens["access"]), RefreshToken(tokens["refresh"])
    self.assertEqual(access["exp"] - access["iat"], 30 * 60)
    self.assertEqual(refresh["exp"] - refresh["iat"], 24 * 60 * 60)

  def test_logout_cancels_the_session(self):
    tokens = self.login()
    self.assertEqual(self.refresh(tokens["refresh"]).status_code, status.HTTP_200_OK)
    response = APIClient().post("/api/auth/logout", {"refresh": tokens["refresh"]}, format="json")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
    self.assertEqual(self.refresh(tokens["refresh"]).status_code, status.HTTP_401_UNAUTHORIZED)

  def test_logout_with_bad_token_is_harmless(self):
    response = APIClient().post("/api/auth/logout", {"refresh": "garbage"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

  def test_refresh_does_not_extend_the_session(self):
    tokens = self.login()
    response = self.refresh(tokens["refresh"])
    # no new refresh token is handed out, so the original sign-in limit still applies
    self.assertNotIn("refresh", response.data)

  def test_expired_session_is_rejected(self):
    from datetime import timedelta
    from rest_framework_simplejwt.tokens import RefreshToken
    token = RefreshToken.for_user(self.student)
    token.set_exp(lifetime=-timedelta(seconds=1))
    self.assertEqual(self.refresh(str(token)).status_code, status.HTTP_401_UNAUTHORIZED)


class SrsComplianceTest(TestCase):
  """Requirements from the OASIS SRS that the API itself enforces."""

  def setUp(self):
    self.student = make_user("2024-00001")
    self.event = Event.objects.create_event(title="Assembly", date="2026-07-13")

  def test_fr28_one_attendance_record_per_event_and_student(self):
    from django.db import IntegrityError, transaction
    Attendance.objects.create(user=self.student, event=self.event)
    with self.assertRaises(IntegrityError), transaction.atomic():
      Attendance.objects.create(user=self.student, event=self.event)
    self.assertEqual(Attendance.objects.count(), 1)

  def test_db05_bio_and_talent_lengths(self):
    client = authenticated_client(self.student)
    self.assertEqual(client.patch("/api/user/me", {"bio": "x" * 300, "talent": "y" * 80}, format="json").status_code, status.HTTP_200_OK)
    self.assertEqual(client.patch("/api/user/me", {"bio": "x" * 301}, format="json").status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(client.patch("/api/user/me", {"talent": "y" * 81}, format="json").status_code, status.HTTP_400_BAD_REQUEST)

  def test_sec06_first_login_password_needs_8_characters(self):
    User.objects.filter(pk=self.student.pk).update(must_change_password=True)
    self.student.refresh_from_db()
    client = authenticated_client(self.student)
    response = client.post("/api/user/me/password", {"current_password": "JMC090907", "new_password": "Short12"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    response = client.post("/api/user/me/password", {"current_password": "JMC090907", "new_password": "LongEnough1"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)

  def test_fr07_staff_change_own_password_with_6_characters(self):
    scanner = staff_user("scanner")
    client = authenticated_client(scanner)
    response = client.post("/api/user/me/password", {"current_password": "wrong", "new_password": "Abc123"}, format="json")
    self.assertEqual(response.data["current_password"][0], "Current password is incorrect.")
    response = client.post("/api/user/me/password", {"current_password": "StaffPass1", "new_password": "Abc123"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    scanner.refresh_from_db()
    self.assertTrue(scanner.check_password("Abc123"))

  def test_sec08_only_admins_read_password_requests(self):
    User.objects.filter(pk=self.student.pk).update(password_requested_at="2026-01-01T00:00:00Z")
    admin_view = authenticated_client().get("/api/user", {"role": "student"}).data[0]
    scanner_view = authenticated_client(staff_user("scanner")).get("/api/user", {"role": "student"}).data[0]
    self.assertIsNotNone(admin_view["password_requested_at"])
    self.assertNotIn("password_requested_at", scanner_view)
    own_view = authenticated_client(self.student).get("/api/user/me").data
    self.assertNotIn("password_requested_at", own_view)


class ActivityTrailTest(TestCase):
  """Sign-ins, wrong passwords and key actions of admins and scanners (the Settings > My account page)."""

  def setUp(self):
    self.admin = staff_user("admin")
    self.client = APIClient()

  def login(self, password="StaffPass1", user_agent="Mozilla/5.0 (Windows NT 10.0) Chrome/120 Safari/537"):
    return self.client.post(
      "/api/auth/login",
      {"identifier": self.admin.student_id, "password": password, "portal": "admin"},
      format="json",
      HTTP_USER_AGENT=user_agent,
      HTTP_X_FORWARDED_FOR="203.0.113.9, 10.0.0.1",
    )

  def test_staff_sign_in_is_recorded_with_device_and_ip(self):
    self.assertEqual(self.login().status_code, status.HTTP_200_OK)
    entry = ActivityLog.objects.get(user=self.admin)
    self.assertEqual(entry.kind, "login")
    self.assertEqual(entry.ip_address, "203.0.113.9")
    self.assertEqual(entry.device, "Chrome · Windows · Computer")

  def test_wrong_password_on_a_staff_account_is_recorded_as_failed(self):
    self.assertEqual(self.login(password="nope").status_code, status.HTTP_401_UNAUTHORIZED)
    entry = ActivityLog.objects.get(user=self.admin)
    self.assertEqual(entry.kind, "failed")

  def test_unknown_accounts_and_student_sign_ins_leave_no_trail_but_student_failures_are_counted(self):
    make_user("2024-00500")
    self.client.post("/api/auth/login", {"identifier": "ghost", "password": "x", "portal": "admin"}, format="json")
    self.client.post("/api/auth/login", {"identifier": "2024-00500", "password": "JMC090907", "portal": "student"}, format="json")
    self.assertEqual(ActivityLog.objects.count(), 0)
    # a student's wrong password is kept only so the lockout can count it
    self.client.post("/api/auth/login", {"identifier": "2024-00500", "password": "wrong", "portal": "student"}, format="json")
    self.assertEqual(list(ActivityLog.objects.values_list("kind", flat=True)), ["failed"])

  def test_my_activity_lists_own_trail_only(self):
    other = staff_user("scanner")
    self.login()
    self.login(password="nope")
    ActivityLog.objects.create(user=other, kind="login")
    data = authenticated_client(self.admin).get("/api/user/me/activity").data
    self.assertEqual(len(data["sign_ins"]), 2)
    self.assertEqual(data["failed_last_day"], 1)
    self.assertEqual({row["kind"] for row in data["sign_ins"]}, {"login", "failed"})

  def test_students_cannot_read_the_trail(self):
    student = make_user("2024-00501")
    self.assertEqual(authenticated_client(student).get("/api/user/me/activity").status_code, status.HTTP_403_FORBIDDEN)

  def test_actions_are_recorded(self):
    client = authenticated_client(self.admin)
    client.post("/api/event", {"title": "Orientation", "date": "2026-08-01", "default_points": 5}, format="json")
    client.post("/api/requirement", {"title": "ID Lace", "point_value": 5}, format="json")
    client.post("/api/user/me/password", {"current_password": "StaffPass1", "new_password": "Another1"}, format="json")
    actions = {row["action"]: row["detail"] for row in client.get("/api/user/me/activity").data["actions"]}
    self.assertEqual(actions["event.created"], "Orientation")
    self.assertEqual(actions["requirement.created"], "ID Lace")
    self.assertIn("password.changed", actions)

  def test_staff_can_change_their_own_name(self):
    client = authenticated_client(self.admin)
    response = client.patch("/api/user/me", {"first_name": "Maria", "last_name": "Santos"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.admin.refresh_from_db()
    self.assertEqual((self.admin.first_name, self.admin.last_name), ("Maria", "Santos"))
    self.assertTrue(ActivityLog.objects.filter(user=self.admin, action="profile.updated").exists())

  def test_a_staff_name_cannot_be_blank(self):
    client = authenticated_client(self.admin)
    response = client.patch("/api/user/me", {"first_name": " ", "last_name": ""}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

  def test_staff_cannot_change_role_or_points_through_their_profile(self):
    client = authenticated_client(staff_user("scanner"))
    client.patch("/api/user/me", {"role": "admin", "points": 999}, format="json")
    scanner = User.objects.get(student_id="staff-scanner")
    self.assertEqual(scanner.role, "scanner")
    self.assertEqual(scanner.points, 0)

  def test_only_the_latest_entries_are_kept(self):
    from api import activity
    activity.KEEP_PER_USER = 5
    try:
      for _ in range(8):
        self.login()
    finally:
      activity.KEEP_PER_USER = 200
    self.assertEqual(ActivityLog.objects.filter(user=self.admin).count(), 5)


class ActivityLogFailureTest(TestCase):
  """The security trail must never stop someone from signing in or working."""

  def test_sign_in_still_works_when_the_log_cannot_be_written(self):
    from unittest import mock
    from django.db import DatabaseError
    admin = staff_user("admin")
    with mock.patch("api.activity.ActivityLog.objects.create", side_effect=DatabaseError("no such table")):
      response = APIClient().post(
        "/api/auth/login",
        {"identifier": admin.student_id, "password": "StaffPass1", "portal": "admin"},
        format="json",
      )
    self.assertEqual(response.status_code, status.HTTP_200_OK)


class ClearanceSettingTest(TestCase):
  """The admin decides how many points a student needs; earning more is fine."""

  def test_default_is_automatic(self):
    response = authenticated_client(make_user("2024-00600")).get("/api/settings/clearance")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertIsNone(response.data["required_points"])

  def test_admin_sets_and_clears_it_and_everyone_can_read_it(self):
    admin = authenticated_client()
    self.assertEqual(admin.patch("/api/settings/clearance", {"required_points": 50}, format="json").data["required_points"], 50)
    student = authenticated_client(make_user("2024-00601"))
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(student.get("/api/settings/clearance").data["required_points"], 50)
    self.assertEqual(scanner.get("/api/settings/clearance").data["required_points"], 50)
    self.assertIsNone(admin.patch("/api/settings/clearance", {"required_points": None}, format="json").data["required_points"])
    self.assertIsNone(student.get("/api/settings/clearance").data["required_points"])

  def test_only_admins_can_change_it(self):
    for client in (authenticated_client(staff_user("scanner")), authenticated_client(make_user("2024-00602"))):
      response = client.patch("/api/settings/clearance", {"required_points": 10}, format="json")
      self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    self.assertIsNone(ClearanceSetting.objects.filter(pk=1).values_list("required_points", flat=True).first())

  def test_rejects_values_that_are_not_sensible_targets(self):
    admin = authenticated_client()
    for bad in (0, -5, "abc", 1.5 * 0 + 100001, True, [10]):
      response = admin.patch("/api/settings/clearance", {"required_points": bad}, format="json")
      self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, bad)

  def test_changing_it_is_recorded_for_the_admin(self):
    admin = staff_user("admin")
    authenticated_client(admin).patch("/api/settings/clearance", {"required_points": 80}, format="json")
    entry = ActivityLog.objects.get(user=admin, action="settings.clearance")
    self.assertEqual(entry.detail, "80 points")


class ClearanceSettingUnmigratedTest(TestCase):
  def test_saving_says_what_is_wrong_when_the_table_is_missing(self):
    from unittest import mock
    from django.db import DatabaseError
    with mock.patch("api.views.ClearanceSetting.objects.filter", side_effect=DatabaseError("no such table")):
      response = authenticated_client().patch("/api/settings/clearance", {"required_points": 40}, format="json")
    self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
    self.assertIn("migrate", response.data["detail"])


class BulkAccountTest(TestCase):

  def setUp(self):
    self.client = authenticated_client()
    for i in range(1, 6):
      User.objects.create_user(f"2025-{i:05d}", None, first_name="S", last_name=str(i), role="student")
    make_user("2025-00009")  # already has a login

  def test_creates_accounts_in_one_request(self):
    ids = [f"2025-{i:05d}" for i in range(1, 6)] + ["2025-00009", "missing-1"]
    response = self.client.post("/api/user/accounts", {"student_ids": ids}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual([r["student_id"] for r in response.data["created"]], ids[:5])
    self.assertEqual({r["student_id"] for r in response.data["skipped"]}, {"2025-00009", "missing-1"})

    created = response.data["created"][0]
    user = User.objects.get(student_id=created["student_id"])
    self.assertTrue(user.must_change_password)
    self.assertEqual(user.temp_password, created["temp_password"])
    self.assertTrue(user.password.startswith("pbkdf2_sha256_temp$"))
    self.assertTrue(user.check_password(created["temp_password"]))

  def test_temp_password_is_rehashed_on_sign_in(self):
    created = self.client.post("/api/user/accounts", {"student_ids": ["2025-00001"]}, format="json").data["created"][0]
    login = APIClient().post(
      "/api/auth/login",
      {"identifier": "2025-00001", "password": created["temp_password"], "portal": "student"},
      format="json",
    )
    self.assertEqual(login.status_code, status.HTTP_200_OK)
    user = User.objects.get(student_id="2025-00001")
    self.assertFalse(user.password.startswith("pbkdf2_sha256_temp$"))  # upgraded to the strong hasher
    self.assertTrue(user.check_password(created["temp_password"]))

  def test_admin_only_and_validates_input(self):
    self.assertEqual(self.client.post("/api/user/accounts", {"student_ids": []}, format="json").status_code, 400)
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(scanner.post("/api/user/accounts", {"student_ids": ["2025-00001"]}, format="json").status_code, 403)


class EventTimesAndCloseTest(TestCase):

  def setUp(self):
    self.admin = staff_user("admin")
    self.client = authenticated_client(self.admin)
    self.student = make_user("2024-00001")
    today = timezone.localdate()
    self.event = Event.objects.create_event(title="Seminar", date=today, default_points=5)

  def scan(self):
    return self.client.post("/api/attendance/scan", {"event": str(self.event.pk), "user": self.student.pk}, format="json")

  def test_time_in_waits_for_the_start(self):
    self.event.date = timezone.localdate() + timezone.timedelta(days=2)
    self.event.save()
    response = self.scan()
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("Time in opens", response.data["detail"])
    self.assertFalse(Attendance.objects.exists())

  def test_time_out_waits_for_the_end(self):
    import datetime
    self.event.start_time = datetime.time(0, 0)
    self.event.end_time = datetime.time(23, 59, 59)
    self.event.save()
    self.assertEqual(self.scan().data["action"], "in")
    early = self.scan()
    self.assertEqual(early.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("Time out opens at 11:59 PM", early.data["detail"])
    self.assertIsNone(Attendance.objects.get().time_out)
    self.student.refresh_from_db()
    self.assertEqual(self.student.points, 0)

  def test_closed_event_stops_scanning_until_reopened(self):
    response = self.client.post(f"/api/event/{self.event.pk}/close")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertIsNotNone(response.data["closed_at"])
    blocked = self.scan()
    self.assertEqual(blocked.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("closed", blocked.data["detail"])

    reopened = self.client.delete(f"/api/event/{self.event.pk}/close")
    self.assertIsNone(reopened.data["closed_at"])
    self.assertEqual(self.scan().data["action"], "in")

  def test_only_admins_close_events(self):
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(scanner.post(f"/api/event/{self.event.pk}/close").status_code, status.HTTP_403_FORBIDDEN)

  def test_end_time_must_be_after_start(self):
    response = self.client.patch(f"/api/event/{self.event.pk}", {"start_time": "10:00", "end_time": "09:00"}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("end_time", response.data)


class MakeAdminTest(TestCase):

  def setUp(self):
    self.admin = staff_user("admin")
    self.client = authenticated_client(self.admin)

  def test_student_with_login_becomes_admin(self):
    make_user("2024-00001")
    response = self.client.post("/api/user/2024-00001/make-admin")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertIsNone(response.data["temp_password"])
    self.assertEqual(User.objects.get(student_id="2024-00001").role, "admin")
    login = APIClient().post("/api/auth/login", {"identifier": "2024-00001", "password": "JMC090907", "portal": "admin"}, format="json")
    self.assertEqual(login.status_code, status.HTTP_200_OK)

  def test_student_without_login_gets_temp_password(self):
    User.objects.create_user("2024-00002", None, first_name="No", last_name="Login", role="student")
    response = self.client.post("/api/user/2024-00002/make-admin")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    user = User.objects.get(student_id="2024-00002")
    self.assertEqual(user.role, "admin")
    self.assertTrue(user.must_change_password)
    self.assertTrue(user.check_password(response.data["temp_password"]))

  def test_guards(self):
    self.assertEqual(self.client.post(f"/api/user/{self.admin.student_id}/make-admin").status_code, 400)
    make_user("2024-00003")
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(scanner.post("/api/user/2024-00003/make-admin").status_code, 403)


class DeleteStudentsTest(TestCase):

  def setUp(self):
    self.admin = staff_user("admin")
    self.client = authenticated_client(self.admin)
    self.scanner = staff_user("scanner")
    User.objects.create_user("admin-02", "AdminPass1", first_name="Other", last_name="Admin", role="admin")
    for i in range(1, 4):
      make_user(f"2024-0000{i}")

  def test_delete_all_removes_only_students(self):
    response = self.client.post("/api/user/bulk-delete", {"all_students": True}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertEqual(response.data["deleted"], 3)
    self.assertFalse(User.objects.filter(role="student").exists())
    self.assertEqual(set(User.objects.values_list("student_id", flat=True)), {"staff-admin", "staff-scanner", "admin-02"})

  def test_listed_delete_skips_staff(self):
    response = self.client.post(
      "/api/user/bulk-delete", {"student_ids": ["2024-00001", "admin-02", "staff-scanner"]}, format="json"
    )
    self.assertEqual(response.data["deleted"], 1)
    self.assertTrue(User.objects.filter(student_id="admin-02").exists())
    self.assertTrue(User.objects.filter(student_id="staff-scanner").exists())

  def test_scanners_cannot_delete(self):
    scanner = authenticated_client(self.scanner)
    response = scanner.post("/api/user/bulk-delete", {"all_students": True}, format="json")
    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    self.assertEqual(User.objects.filter(role="student").count(), 3)


class LoginLockoutTest(TestCase):
  """Too many wrong passwords lock an account for a few minutes."""

  def setUp(self):
    self.client = APIClient()
    self.student = make_user("2024-00001")
    self.other = make_user("2024-00002")

  def login(self, identifier, password):
    return self.client.post("/api/auth/login", {"identifier": identifier, "password": password, "portal": "student"}, format="json")

  def test_five_wrong_passwords_lock_the_account_even_for_the_right_one(self):
    for _ in range(5):
      self.assertEqual(self.login("2024-00001", "wrong").status_code, status.HTTP_401_UNAUTHORIZED)
    locked = self.login("2024-00001", "JMC090907")
    self.assertEqual(locked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
    self.assertIn("Too many", locked.data["detail"])

  def test_other_accounts_are_not_affected(self):
    for _ in range(5):
      self.login("2024-00001", "wrong")
    self.assertEqual(self.login("2024-00002", "JMC090907").status_code, status.HTTP_200_OK)

  def test_the_lock_ends_after_the_wait(self):
    for _ in range(5):
      self.login("2024-00001", "wrong")
    ActivityLog.objects.filter(user=self.student).update(created_at=timezone.now() - timezone.timedelta(minutes=11))
    self.assertEqual(self.login("2024-00001", "JMC090907").status_code, status.HTTP_200_OK)

  def test_four_wrong_passwords_do_not_lock(self):
    for _ in range(4):
      self.login("2024-00001", "wrong")
    self.assertEqual(self.login("2024-00001", "JMC090907").status_code, status.HTTP_200_OK)


class ScannerPrivacyTest(TestCase):
  """A scanner sees names, numbers and photos, not how to reach a student."""

  def test_scanner_list_leaves_out_contact_details(self):
    make_user("2024-00001")
    scanner = staff_user("scanner")
    rows = authenticated_client(scanner).get("/api/user").data
    row = next(r for r in rows if r["student_id"] == "2024-00001")
    for private in ("email", "contact_number", "address"):
      self.assertNotIn(private, row)
    self.assertIn("first_name", row)

  def test_admin_list_keeps_contact_details(self):
    make_user("2024-00001")
    rows = authenticated_client(staff_user("admin")).get("/api/user").data
    row = next(r for r in rows if r["student_id"] == "2024-00001")
    self.assertIn("email", row)

  def test_scanner_still_sees_their_own_email(self):
    scanner = staff_user("scanner")
    scanner.email = "scan@school.edu"; scanner.save()
    self.assertEqual(authenticated_client(scanner).get("/api/user/me").data["email"], "scan@school.edu")


class RoleChangeTest(TestCase):

  def setUp(self):
    self.admin = staff_user("admin")
    self.client = authenticated_client(self.admin)

  def role(self, student_id, role):
    return self.client.post(f"/api/user/{student_id}/role", {"role": role}, format="json")

  def test_student_to_scanner_and_back(self):
    User.objects.create_user("2024-00010", None, first_name="No", last_name="Login", role="student")
    response = self.role("2024-00010", "scanner")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.assertIsNotNone(response.data["temp_password"])  # had no login yet
    self.assertEqual(User.objects.get(student_id="2024-00010").role, "scanner")

    back = self.role("2024-00010", "student")
    self.assertEqual(back.status_code, status.HTTP_200_OK)
    self.assertIsNone(back.data["temp_password"])
    self.assertEqual(User.objects.get(student_id="2024-00010").role, "student")

  def test_admin_to_scanner_takes_admin_rights_away(self):
    other = User.objects.create_user("admin-02", "AdminPass1", first_name="O", last_name="A", role="admin")
    self.assertEqual(self.role("admin-02", "scanner").status_code, status.HTTP_200_OK)
    as_scanner = authenticated_client(User.objects.get(pk=other.pk))
    self.assertEqual(as_scanner.post("/api/user/bulk-delete", {"all_students": True}, format="json").status_code, 403)

  def test_guards(self):
    self.assertEqual(self.role(self.admin.student_id, "student").status_code, 400)  # not yourself
    make_user("2024-00011")
    self.assertEqual(self.role("2024-00011", "teacher").status_code, 400)
    self.assertEqual(self.role("2024-00011", "student").status_code, 400)  # already a student
    scanner = authenticated_client(staff_user("scanner"))
    response = scanner.post("/api/user/2024-00011/role", {"role": "admin"}, format="json")
    self.assertEqual(response.status_code, 403)


class EventReportTest(TestCase):

  def setUp(self):
    self.admin = staff_user("admin")
    self.client = authenticated_client(self.admin)
    self.event = Event.objects.create_event(title="Seminar", date=timezone.localdate(), default_points=10, program_for=["BSIT"])
    self.done = make_user("2024-00001", program="BSIT", first_name="Ana", last_name="Cruz")
    self.half = make_user("2024-00002", program="BSIT", first_name="Ben", last_name="Diaz")
    self.away = make_user("2024-00003", program="BSIT", first_name="Cara", last_name="Reyes")
    make_user("2024-00004", program="BSCS")  # another program: not eligible
    now = timezone.now()
    Attendance.objects.create(user=self.done, event=self.event, timestamp=now, time_out=now, points_awarded=10)
    Attendance.objects.create(user=self.half, event=self.event, timestamp=now, points_awarded=0)

  def test_report_counts_and_rows(self):
    response = self.client.get(f"/api/event/{self.event.pk}/report")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    totals = response.data["totals"]
    self.assertEqual((totals["eligible"], totals["timed_in"], totals["completed"], totals["absent"]), (3, 2, 1, 1))
    self.assertEqual(totals["attendance_rate"], 33.3)
    self.assertEqual(totals["points_awarded"], 10)
    statuses = {r["student_id"]: r["status"] for r in response.data["rows"]}
    self.assertEqual(statuses, {"2024-00001": "Completed", "2024-00002": "Timed in only", "2024-00003": "Absent"})
    self.assertTrue(response.data["provisional"])

  def test_closed_event_is_final(self):
    self.client.post(f"/api/event/{self.event.pk}/close")
    self.assertFalse(self.client.get(f"/api/event/{self.event.pk}/report").data["provisional"])

  def test_admins_only(self):
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(scanner.get(f"/api/event/{self.event.pk}/report").status_code, status.HTTP_403_FORBIDDEN)


class SemesterTest(TestCase):

  def setUp(self):
    from api.models import Semester
    self.Semester = Semester
    self.admin = staff_user("admin")
    self.client = authenticated_client(self.admin)
    self.current = Semester.objects.get(is_active=True)  # created by the migration
    self.student = make_user("2024-00001", program="BSIT")
    self.event = Event.objects.create_event(title="Assembly", date=timezone.localdate(), default_points=10)
    self.req = Requirement.objects.create(title="Shirt", point_value=5)
    now = timezone.now()
    Attendance.objects.create(user=self.student, event=self.event, timestamp=now, time_out=now, points_awarded=10)

  def next_semester(self):
    return self.client.post("/api/semester", {"school_year": "2027-2028", "term": "1ST",
                                              "start_date": "2027-08-01", "end_date": "2027-12-20"}, format="json")

  def test_new_records_join_the_active_semester(self):
    self.assertEqual(self.event.semester, self.current)
    self.assertEqual(self.req.semester, self.current)
    created = self.client.post("/api/requirement", {"title": "Lanyard", "point_value": 5}, format="json")
    self.assertEqual(str(created.data["semester"]), str(self.current.pk))

  def test_validation(self):
    bad = self.client.post("/api/semester", {"school_year": "2027-2029", "term": "1ST", "start_date": "2027-08-01", "end_date": "2027-07-01"}, format="json")
    self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertEqual(self.next_semester().status_code, status.HTTP_201_CREATED)
    self.assertEqual(self.next_semester().status_code, status.HTTP_400_BAD_REQUEST)  # duplicate

  def test_close_requires_closed_events(self):
    nxt = self.next_semester().data
    response = self.client.post(f"/api/semester/{self.current.pk}/close", {"next": nxt["semester_id"]}, format="json")
    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    self.assertIn("Close every event", response.data["detail"])

  def test_close_saves_clearance_and_switches(self):
    self.client.patch("/api/settings/clearance", {"required_points": 10}, format="json")
    self.client.post(f"/api/event/{self.event.pk}/close")
    nxt = self.next_semester().data
    response = self.client.post(f"/api/semester/{self.current.pk}/close", {"next": nxt["semester_id"]}, format="json")
    self.assertEqual(response.status_code, status.HTTP_200_OK)
    self.current.refresh_from_db()
    self.assertIsNotNone(self.current.closed_at)
    row = next(r for r in self.current.final_clearance if r["student_id"] == "2024-00001")
    self.assertEqual((row["event_points"], row["total"], row["target"], row["cleared"]), (10, 10, 10, True))
    # the new semester is active and starts empty
    self.assertEqual(str(self.Semester.objects.get(is_active=True).pk), nxt["semester_id"])
    self.assertEqual(self.client.get("/api/event").data, [])
    self.assertEqual(self.client.get("/api/attendance").data, [])
    self.assertEqual(self.client.get("/api/settings/clearance").data["required_points"], 10)  # carried over
    # the closed semester can still be read, but not changed
    old = self.client.get(f"/api/event?semester={self.current.pk}").data
    self.assertEqual(len(old), 1)
    edit = self.client.patch(f"/api/event/{self.event.pk}", {"title": "Changed"}, format="json")
    self.assertEqual(edit.status_code, status.HTTP_400_BAD_REQUEST)
    toggle = self.client.post("/api/requirement/completion/toggle", {"student": "2024-00001", "requirement": str(self.req.pk)}, format="json")
    self.assertEqual(toggle.status_code, status.HTTP_400_BAD_REQUEST)
    # the student sees their own result
    student = APIClient(); student.force_authenticate(self.student)
    mine = next(s for s in student.get("/api/semester").data if s["semester_id"] == str(self.current.pk))
    self.assertTrue(mine["my_result"]["cleared"])

  def test_only_admins_manage_semesters(self):
    scanner = authenticated_client(staff_user("scanner"))
    self.assertEqual(scanner.post("/api/semester", {"school_year": "2027-2028", "term": "1ST", "start_date": "2027-08-01", "end_date": "2027-12-20"}, format="json").status_code, 403)
    self.assertEqual(scanner.get(f"/api/semester/{self.current.pk}/clearance").status_code, 403)


class BatchScanTest(TestCase):

  def setUp(self):
    import datetime
    self.dt = datetime
    self.scanner = staff_user("scanner")
    self.client = authenticated_client(self.scanner)
    today = timezone.localdate()
    self.event = Event.objects.create_event(title="Seminar", date=today, default_points=10,
                                            start_time=datetime.time(0, 0), end_time=datetime.time(0, 1), program_for=["BSIT"])
    self.a = make_user("2024-00001", program="BSIT")
    self.b = make_user("2024-00002", program="BSIT")
    self.cs = make_user("2024-00003", program="BSCS")

  def at(self, minutes):
    base = timezone.make_aware(self.dt.datetime.combine(timezone.localdate(), self.dt.time(0, 0)))
    return (base + self.dt.timedelta(minutes=minutes)).isoformat()

  def send(self, *scans):
    return self.client.post("/api/attendance/batch", {"scans": [
      {"client_id": f"c{i}", "event": str(self.event.pk), "user": u, "scanned_at": t} for i, (u, t) in enumerate(scans)]}, format="json")

  def test_in_and_out_in_one_batch_use_the_scan_times(self):
    r = self.send(("2024-00001", self.at(0.5)), ("2024-00001", self.at(2)), ("2024-00002", self.at(0.5)))
    states = {x["client_id"]: x["status"] for x in r.data["results"]}
    self.assertEqual(states, {"c0": "in", "c1": "out", "c2": "in"})
    rec = Attendance.objects.get(user=self.a)
    self.assertEqual(rec.points_awarded, 10)
    self.a.refresh_from_db(); self.assertEqual(self.a.points, 10)

  def test_early_time_out_wrong_program_and_unknown_are_rejected(self):
    self.send(("2024-00001", self.at(0)))
    r = self.send(("2024-00001", self.at(0.5)), ("2024-00003", self.at(0.5)), ("9999-99999", self.at(0.5)))
    self.assertEqual([x["status"] for x in r.data["results"]], ["rejected"] * 3)
    self.assertEqual(Attendance.objects.get(user=self.a).time_out, None)

  def test_resending_is_harmless(self):
    first = self.send(("2024-00001", self.at(0.5)))
    again = self.send(("2024-00001", self.at(0.5)))
    self.assertEqual(first.data["results"][0]["status"], "in")
    self.assertIn(again.data["results"][0]["status"], ("already", "rejected"))
    self.assertEqual(Attendance.objects.filter(user=self.a).count(), 1)

  def test_offline_scans_made_before_closing_still_count(self):
    Event.objects.filter(pk=self.event.pk).update(closed_at=timezone.now())
    r = self.send(("2024-00001", self.at(0.5)))
    self.assertEqual(r.data["results"][0]["status"], "in")
    late = self.send(("2024-00002", (timezone.now() + self.dt.timedelta(minutes=1)).isoformat()))
    self.assertEqual(late.data["results"][0]["status"], "rejected")

  def test_students_cannot_upload_scans(self):
    student = APIClient(); student.force_authenticate(self.a)
    self.assertEqual(student.post("/api/attendance/batch", {"scans": [{"event": str(self.event.pk), "user": "2024-00001"}]}, format="json").status_code, 403)


class SingleLoginTest(TestCase):

  def login(self, identifier, password):
    return APIClient().post("/api/auth/login", {"identifier": identifier, "password": password, "portal": "any"}, format="json")

  def test_every_role_signs_in_on_one_page(self):
    make_user("2024-00001")
    staff_user("admin"); staff_user("scanner")
    self.assertEqual(self.login("2024-00001", "JMC090907").data["user"]["role"], "student")
    self.assertEqual(self.login("staff-admin", "StaffPass1").data["user"]["role"], "admin")
    self.assertEqual(self.login("STAFF-SCANNER", "StaffPass1").data["user"]["role"], "scanner")
    self.assertEqual(self.login("staff-admin", "wrong").status_code, status.HTTP_401_UNAUTHORIZED)
