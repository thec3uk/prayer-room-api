from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from small_groups.models import C3Group, C3GroupMembership


class C3GroupModelTests(TestCase):
    def test_str_returns_name(self):
        group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=46)
        self.assertEqual(str(group), "Wednesday Women")

    def test_churchsuite_id_must_be_unique(self):
        C3Group.objects.create(name="Wednesday Women", churchsuite_id=46)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                C3Group.objects.create(name="Duplicate", churchsuite_id=46)

    def test_is_active_defaults_to_true(self):
        group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=46)
        self.assertTrue(group.is_active)

    def test_slug_auto_generated_from_name(self):
        group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=46)
        self.assertEqual(group.slug, "wednesday-women")

    def test_slug_disambiguated_on_collision(self):
        C3Group.objects.create(name="Home Group", churchsuite_id=1)
        second = C3Group.objects.create(name="Home Group", churchsuite_id=2)
        self.assertEqual(second.slug, "home-group-2")

    def test_explicit_slug_not_overwritten(self):
        group = C3Group.objects.create(
            name="Wednesday Women", churchsuite_id=46, slug="custom-slug"
        )
        self.assertEqual(group.slug, "custom-slug")

    def test_slug_must_be_unique(self):
        C3Group.objects.create(name="Group A", churchsuite_id=1, slug="shared-slug")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                C3Group.objects.create(
                    name="Group B", churchsuite_id=2, slug="shared-slug"
                )


class C3GroupMembershipModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="jenny", email="jenny@example.com")
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=46)

    def test_membership_links_user_and_group_via_m2m(self):
        C3GroupMembership.objects.create(
            user=self.user, group=self.group, last_synced_at=timezone.now()
        )
        self.assertIn(self.group, self.user.c3_groups.all())
        self.assertIn(self.user, self.group.members.all())

    def test_duplicate_membership_raises_integrity_error(self):
        C3GroupMembership.objects.create(
            user=self.user, group=self.group, last_synced_at=timezone.now()
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                C3GroupMembership.objects.create(
                    user=self.user, group=self.group, last_synced_at=timezone.now()
                )
