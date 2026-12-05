
import unittest
import tempfile
from pathlib import Path

import database
from app import app


class QuestTrackerTests(unittest.TestCase):

    # Prepare an isolated database before each test
    def setUp(self):

        self.original_database = database.DATABASE_NAME

        self.temp_dir = tempfile.TemporaryDirectory()

        database.DATABASE_NAME = str(
            Path(self.temp_dir.name) / "test.db"
        )

        self.addCleanup(self.temp_dir.cleanup)
        self.addCleanup(
            setattr,
            database,
            "DATABASE_NAME",
            self.original_database
        )

        database.initialize_database()

        app.config["TESTING"] = True

        self.client = app.test_client()
   
    # Helper to register a player
    def _register_player(self, user_id, display_name):

        response = self.client.post(
            "/players",
            json={
                "discord_user_id": user_id,
                "display_name": display_name
            }
        )

        self.assertEqual(response.status_code, 200)

        return response

    # Helper to create a campaign
    def _create_campaign(
        self,
        name="Curse of Strahd",
        guild_id="10001",
        dm_id="101"
    ):

        self._register_player(dm_id, "Test DM")

        response = self.client.post(
            "/campaigns",
            json={
                "discord_guild_id": guild_id,
                "name": name,
                "dm_user_id": dm_id
            }
        )

        self.assertEqual(response.status_code, 201)

        return response.get_json()["campaign_id"]

    # Helper to add a campaign member
    def _add_member(
        self,
        campaign_id,
        user_id,
        display_name,
        dm_id="101"
    ):

        self._register_player(user_id, display_name)

        response = self.client.post(
            f"/campaigns/{campaign_id}/members",
            json={
                "discord_user_id": user_id,
                "requester_id": dm_id
            }
        )

        self.assertEqual(response.status_code, 200)

        return response

    # Helper to create a quest
    def _create_quest(
        self,
        campaign_id,
        title="Defeat Strahd",
        description="Defeat the vampire lord.",
        requester_id="101"
    ):

        response = self.client.post(
            f"/campaigns/{campaign_id}/quests",
            json={
                "title": title,
                "description": description,
                "requester_id": requester_id
            }
        )

        self.assertEqual(response.status_code, 201)

        return response.get_json()["quest_id"]


    # Helper to assign a quest
    def _assign_quest(
        self,
        quest_id,
        user_id,
        requester_id="101"
    ):

        response = self.client.post(
            f"/quests/{quest_id}/assignments",
            json={
                "discord_user_id": user_id,
                "requester_id": requester_id
            }
        )

        self.assertEqual(response.status_code, 201)

        return response

    # Helper to prepare a quest with assigned players
    def _setup_assigned_quest(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")
        self._add_member(campaign_id, "103", "Bob")
        self._add_member(campaign_id, "104", "Charlie")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")
        self._assign_quest(quest_id, "103")

        return quest_id

    # Helper to perform a quest status transition
    def _quest_action(
        self,
        quest_id,
        action,
        requester_id,
        expected_status=200
    ):

        response = self.client.post(
            f"/quests/{quest_id}/{action}",
            json={"requester_id": requester_id}
        )

        self.assertEqual(
            response.status_code,
            expected_status
        )

        return response

    # Helper to retrieve quest information
    def _get_quest(self, quest_id, requester_id="101"):

        response = self.client.get(
            f"/quests/{quest_id}?requester_id={requester_id}"
        )

        self.assertEqual(response.status_code, 200)

        return response.get_json()["quest"]

    # Test microservice availability
    def test_health(self):

        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.get_json()["status"],
            "online"
        )
  
    # Test successful player registration
    def test_player_registration(self):

        response = self._register_player("101", "Test DM")

        self.assertEqual(
            response.get_json()["discord_user_id"],
            "101"
        )

    # Test updating an existing player
    def test_player_update(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        self._register_player("102", "Alice Updated")

        response = self.client.get(
            f"/campaigns/{campaign_id}/members"
        )

        self.assertEqual(response.status_code, 200)

        members = response.get_json()["members"]

        alice = [
            member for member in members
            if member["discord_user_id"] == "102"
        ]

        self.assertEqual(len(alice), 1)

        self.assertEqual(
            alice[0]["display_name"],
            "Alice Updated"
        )

    # Test missing Discord user ID
    def test_player_missing_id(self):

        response = self.client.post(
            "/players",
            json={"display_name": "Alice"}
        )

        self.assertEqual(response.status_code, 400)

    # Test invalid Discord user ID
    def test_player_invalid_id(self):

        response = self.client.post(
            "/players",
            json={
                "discord_user_id": 102,
                "display_name": "Alice"
            }
        )

        self.assertEqual(response.status_code, 400)

    # Test malformed JSON
    def test_player_invalid_json(self):

        response = self.client.post(
            "/players",
            data="invalid json",
            content_type="application/json"
        )

        self.assertEqual(response.status_code, 400)
  
    # Test successful campaign creation
    def test_campaign_creation(self):

        campaign_id = self._create_campaign()

        response = self.client.get(
            f"/campaigns/{campaign_id}"
        )

        self.assertEqual(response.status_code, 200)

        campaign = response.get_json()["campaign"]

        self.assertEqual(campaign["name"], "Curse of Strahd")
        self.assertEqual(campaign["dm_user_id"], "101")
        self.assertEqual(campaign["discord_guild_id"], "10001")

    # Test duplicate campaign prevention
    def test_campaign_duplicate(self):

        self._create_campaign()

        response = self.client.post(
            "/campaigns",
            json={
                "discord_guild_id": "10001",
                "name": "Curse of Strahd",
                "dm_user_id": "101"
            }
        )

        self.assertEqual(response.status_code, 409)

    # Test multiple campaigns within one guild
    def test_campaign_multiple(self):

        self._create_campaign("Curse of Strahd")
        self._create_campaign("Dragon Heist")

        response = self.client.get(
            "/campaigns?discord_guild_id=10001"
        )

        self.assertEqual(response.status_code, 200)

        campaigns = response.get_json()["campaigns"]

        self.assertEqual(len(campaigns), 2)

    # Test campaign isolation between Discord servers
    def test_campaign_guild_isolation(self):

        self._create_campaign(
            "Curse of Strahd",
            guild_id="10001"
        )

        self._create_campaign(
            "Dragon Heist",
            guild_id="20001"
        )

        response = self.client.get(
            "/campaigns?discord_guild_id=10001"
        )

        self.assertEqual(response.status_code, 200)

        campaigns = response.get_json()["campaigns"]

        self.assertEqual(len(campaigns), 1)

        self.assertEqual(
            campaigns[0]["name"],
            "Curse of Strahd"
        )

    # Test missing campaign fields
    def test_campaign_missing_fields(self):

        response = self.client.post(
            "/campaigns",
            json={"name": "Curse of Strahd"}
        )

        self.assertEqual(response.status_code, 400)

    # Test nonexistent campaign retrieval
    def test_campaign_not_found(self):

        response = self.client.get("/campaigns/999")

        self.assertEqual(response.status_code, 404)

    # Test missing guild ID
    def test_campaign_missing_guild(self):

        response = self.client.get("/campaigns")

        self.assertEqual(response.status_code, 400)
  
    # Test automatic DM membership
    def test_campaign_dm_membership(self):

        campaign_id = self._create_campaign()

        response = self.client.get(
            f"/campaigns/{campaign_id}/members"
        )

        self.assertEqual(response.status_code, 200)

        members = response.get_json()["members"]

        self.assertEqual(len(members), 1)

        self.assertEqual(
            members[0]["discord_user_id"],
            "101"
        )

    # Test successful member addition
    def test_campaign_add_member(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        response = self.client.get(
            f"/campaigns/{campaign_id}/members"
        )

        self.assertEqual(response.status_code, 200)

        members = response.get_json()["members"]

        member_ids = {
            member["discord_user_id"]
            for member in members
        }

        self.assertEqual(member_ids, {"101", "102"})
    
    # Test duplicate membership prevention
    def test_campaign_duplicate_member(self):

        campaign_id = self._create_campaign()

        # Add Alice to the campaign
        self._add_member(campaign_id, "102", "Alice")

        # Attempt to add Alice again
        response = self.client.post(
            f"/campaigns/{campaign_id}/members",
            json={
                "discord_user_id": "102",
                "requester_id": "101"
            }
        )

        # Verify duplicate membership is rejected
        self.assertEqual(response.status_code, 400)

        # Retrieve campaign members
        response = self.client.get(
            f"/campaigns/{campaign_id}/members"
        )

        self.assertEqual(response.status_code, 200)

        # Verify only the DM and Alice are members
        members = response.get_json()["members"]

        self.assertEqual(len(members), 2)

        member_ids = {
            member["discord_user_id"]
            for member in members
        }

        self.assertEqual(member_ids, {"101", "102"})

    # Test unauthorized member addition
    def test_campaign_unauthorized_member_add(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        self._register_player("103", "Bob")

        response = self.client.post(
            f"/campaigns/{campaign_id}/members",
            json={
                "discord_user_id": "103",
                "requester_id": "102"
            }
        )

        self.assertEqual(response.status_code, 403)

        response = self.client.get(
            f"/campaigns/{campaign_id}/members"
        )

        self.assertEqual(response.status_code, 200)

        member_ids = {
            member["discord_user_id"]
            for member in response.get_json()["members"]
        }

        self.assertNotIn("103", member_ids)

    # Test retrieving members of nonexistent campaign
    def test_campaign_members_not_found(self):

        response = self.client.get(
            "/campaigns/999/members"
        )

        self.assertEqual(response.status_code, 404)

    # Test successful quest creation
    def test_quest_creation(self):

        campaign_id = self._create_campaign()
        quest_id = self._create_quest(campaign_id)

        response = self.client.get(
            f"/quests/{quest_id}?requester_id=101"
        )

        self.assertEqual(response.status_code, 200)

        quest = response.get_json()["quest"]

        self.assertEqual(quest["title"], "Defeat Strahd")
        self.assertEqual(quest["campaign_id"], campaign_id)
        self.assertEqual(quest["status"], "Pending")
        self.assertIsNone(quest["progress"])
        self.assertIsNone(quest["completed_at"])

    # Test unauthorized quest creation
    def test_quest_unauthorized_creation(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        response = self.client.post(
            f"/campaigns/{campaign_id}/quests",
            json={
                "title": "Find Treasure",
                "description": "Find hidden treasure.",
                "requester_id": "102"
            }
        )

        self.assertEqual(response.status_code, 403)

    # Test invalid quest data
    def test_quest_invalid_data(self):

        campaign_id = self._create_campaign()

        response = self.client.post(
            f"/campaigns/{campaign_id}/quests",
            json={
                "title": "",
                "description": "Test description.",
                "requester_id": "101"
            }
        )

        self.assertEqual(response.status_code, 400)

    # Test unassigned player visibility
    def test_quest_unassigned_visibility(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        response = self.client.get(
            f"/quests/{quest_id}?requester_id=102"
        )

        self.assertEqual(response.status_code, 404)

    # Test DM quest list
    def test_quest_dm_list(self):

        campaign_id = self._create_campaign()

        self._create_quest(campaign_id)
        self._create_quest(
            campaign_id,
            title="Rescue Merchant"
        )

        response = self.client.get(
            f"/campaigns/{campaign_id}/quests?requester_id=101"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            len(response.get_json()["quests"]),
            2
        )

    # Test player quest list filtering
    def test_quest_player_list(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        self._create_quest(
            campaign_id,
            title="Secret Quest"
        )

        self._assign_quest(quest_id, "102")

        response = self.client.get(
            f"/campaigns/{campaign_id}/quests?requester_id=102"
        )

        self.assertEqual(response.status_code, 200)

        quests = response.get_json()["quests"]

        self.assertEqual(len(quests), 1)
        self.assertEqual(quests[0]["quest_id"], quest_id)

    # Test missing requester ID
    def test_quest_missing_requester(self):

        campaign_id = self._create_campaign()
        quest_id = self._create_quest(campaign_id)

        response = self.client.get(
            f"/quests/{quest_id}"
        )

        self.assertEqual(response.status_code, 400)

    # Test unauthorized quest deletion
    def test_quest_unauthorized_deletion(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")

        response = self.client.delete(
            f"/quests/{quest_id}?requester_id=102"
        )

        self.assertEqual(response.status_code, 404)

        # Verify the quest still exists
        response = self.client.get(
            f"/quests/{quest_id}?requester_id=101"
        )

        self.assertEqual(response.status_code, 200)

    # Test successful quest deletion
    def test_quest_deletion(self):

        campaign_id = self._create_campaign()
        quest_id = self._create_quest(campaign_id)

        response = self.client.delete(
            f"/quests/{quest_id}?requester_id=101"
        )

        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            f"/quests/{quest_id}?requester_id=101"
        )

        self.assertEqual(response.status_code, 404)

    # Test successful quest assignment
    def test_assignment_creation(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")

        response = self.client.get(
            f"/quests/{quest_id}?requester_id=102"
        )

        self.assertEqual(response.status_code, 200)

    # Test duplicate quest assignment
    def test_assignment_duplicate(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")

        response = self.client.post(
            f"/quests/{quest_id}/assignments",
            json={
                "discord_user_id": "102",
                "requester_id": "101"
            }
        )

        self.assertEqual(response.status_code, 409)

    # Test assigning a nonmember
    def test_assignment_nonmember(self):

        campaign_id = self._create_campaign()

        self._register_player("105", "David")

        quest_id = self._create_quest(campaign_id)

        response = self.client.post(
            f"/quests/{quest_id}/assignments",
            json={
                "discord_user_id": "105",
                "requester_id": "101"
            }
        )

        self.assertEqual(response.status_code, 400)

    # Test unauthorized quest assignment
    def test_assignment_unauthorized(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")
        self._add_member(campaign_id, "103", "Bob")

        quest_id = self._create_quest(campaign_id)

        response = self.client.post(
            f"/quests/{quest_id}/assignments",
            json={
                "discord_user_id": "103",
                "requester_id": "102"
            }
        )

        self.assertEqual(response.status_code, 403)

    # Test assigning the entire party
    def test_assignment_party(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")
        self._add_member(campaign_id, "103", "Bob")
        self._add_member(campaign_id, "104", "Charlie")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")

        response = self.client.post(
            f"/quests/{quest_id}/assignments/party",
            json={"requester_id": "101"}
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.get_json()["assigned_count"],
            2
        )

        # Verify all three players are assigned
        response = self.client.get(
            f"/quests/{quest_id}/assignments?requester_id=101"
        )

        self.assertEqual(response.status_code, 200)

        assignments = response.get_json()["assignments"]

        assigned_ids = {
            player["discord_user_id"]
            for player in assignments
        }

        self.assertEqual(
            assigned_ids,
            {"102", "103", "104"}
        )

    # Test repeated party assignment
    def test_assignment_party_repeat(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        for expected_count in (1, 0):

            response = self.client.post(
                f"/quests/{quest_id}/assignments/party",
                json={"requester_id": "101"}
            )

            self.assertEqual(response.status_code, 200)

            self.assertEqual(
                response.get_json()["assigned_count"],
                expected_count
            )

    # Test unauthorized party assignment
    def test_assignment_party_unauthorized(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        response = self.client.post(
            f"/quests/{quest_id}/assignments/party",
            json={"requester_id": "102"}
        )

        self.assertEqual(response.status_code, 403)

    # Test unauthorized assignment retrieval
    def test_assignment_list_unauthorized(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")

        response = self.client.get(
            f"/quests/{quest_id}/assignments?requester_id=102"
        )

        self.assertEqual(response.status_code, 403)

    # Test unauthorized assignment removal
    def test_assignment_removal_unauthorized(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")

        response = self.client.delete(
            f"/quests/{quest_id}/assignments/102?requester_id=102"
        )

        self.assertEqual(response.status_code, 403)

        # Verify Alice retains access
        response = self.client.get(
            f"/quests/{quest_id}?requester_id=102"
        )

        self.assertEqual(response.status_code, 200)

    # Test successful assignment removal
    def test_assignment_removal(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        self._assign_quest(quest_id, "102")

        response = self.client.delete(
            f"/quests/{quest_id}/assignments/102?requester_id=101"
        )

        self.assertEqual(response.status_code, 200)

        # Verify Alice no longer has quest access
        response = self.client.get(
            f"/quests/{quest_id}?requester_id=102"
        )

        self.assertEqual(response.status_code, 404)

    # Test removing a nonexistent assignment
    def test_assignment_removal_not_found(self):

        campaign_id = self._create_campaign()

        self._add_member(campaign_id, "102", "Alice")

        quest_id = self._create_quest(campaign_id)

        response = self.client.delete(
            f"/quests/{quest_id}/assignments/102?requester_id=101"
        )

        self.assertEqual(response.status_code, 404)

    # Test starting a quest
    def test_lifecycle_start(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")

        quest = self._get_quest(quest_id)

        self.assertEqual(quest["status"], "In Progress")

    # Test unauthorized quest start
    def test_lifecycle_start_unauthorized(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(
            quest_id, "start", "104", 403
        )

        quest = self._get_quest(quest_id)

        self.assertEqual(quest["status"], "Pending")

    # Test starting a quest twice
    def test_lifecycle_start_twice(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")

        self._quest_action(
            quest_id, "start", "103", 400
        )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "In Progress"
        )

    # Test shared quest progress
    def test_lifecycle_shared_progress(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")

        response = self.client.patch(
            f"/quests/{quest_id}/progress",
            json={
                "requester_id": "102",
                "progress": "Located Strahd's castle."
            }
        )

        self.assertEqual(response.status_code, 200)

        # Retrieve progress as Bob
        quest = self._get_quest(quest_id, "103")

        self.assertEqual(
            quest["progress"],
            "Located Strahd's castle."
        )

    # Test empty progress rejection
    def test_lifecycle_empty_progress(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")

        response = self.client.patch(
            f"/quests/{quest_id}/progress",
            json={
                "requester_id": "102",
                "progress": ""
            }
        )

        self.assertEqual(response.status_code, 400)

        self.assertIsNone(
            self._get_quest(quest_id)["progress"]
        )

    # Test unauthorized progress update
    def test_lifecycle_progress_unauthorized(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")

        response = self.client.patch(
            f"/quests/{quest_id}/progress",
            json={
                "requester_id": "104",
                "progress": "Unauthorized update."
            }
        )

        self.assertEqual(response.status_code, 403)

        self.assertIsNone(
            self._get_quest(quest_id)["progress"]
        )

    # Test progress update before quest starts
    def test_lifecycle_pending_progress(self):

        quest_id = self._setup_assigned_quest()

        response = self.client.patch(
            f"/quests/{quest_id}/progress",
            json={
                "requester_id": "102",
                "progress": "Premature update."
            }
        )

        self.assertEqual(response.status_code, 400)

    # Test submitting a pending quest
    def test_lifecycle_invalid_submission(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(
            quest_id, "submit", "102", 400
        )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "Pending"
        )

    # Test successful completion request
    def test_lifecycle_submission(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")
        self._quest_action(quest_id, "submit", "102")

        quest = self._get_quest(quest_id)

        self.assertEqual(
            quest["status"],
            "Awaiting Approval"
        )

        self.assertIsNone(quest["completed_at"])

    # Test unauthorized completion request
    def test_lifecycle_submission_unauthorized(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")

        self._quest_action(
            quest_id, "submit", "104", 403
        )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "In Progress"
        )

    # Test progress freeze during approval
    def test_lifecycle_progress_frozen(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")
        self._quest_action(quest_id, "submit", "102")

        response = self.client.patch(
            f"/quests/{quest_id}/progress",
            json={
                "requester_id": "102",
                "progress": "Additional progress."
            }
        )

        self.assertEqual(response.status_code, 400)

    # Test unauthorized quest approval
    def test_lifecycle_approval_unauthorized(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")
        self._quest_action(quest_id, "submit", "102")

        self._quest_action(
            quest_id, "approve", "102", 403
        )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "Awaiting Approval"
        )

    # Test successful DM approval
    def test_lifecycle_approval(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")
        self._quest_action(quest_id, "submit", "102")
        self._quest_action(quest_id, "approve", "101")

        quest = self._get_quest(quest_id)

        self.assertEqual(quest["status"], "Completed")
        self.assertIsNotNone(quest["completed_at"])

    # Test DM rejection and player resubmission
    def test_lifecycle_rejection(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")
        self._quest_action(quest_id, "submit", "102")
        self._quest_action(quest_id, "reject", "101")

        quest = self._get_quest(quest_id)

        self.assertEqual(quest["status"], "In Progress")
        self.assertIsNone(quest["completed_at"])

        # Bob resubmits the quest
        self._quest_action(quest_id, "submit", "103")

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "Awaiting Approval"
        )

    # Test unauthorized rejection
    def test_lifecycle_rejection_unauthorized(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")
        self._quest_action(quest_id, "submit", "102")

        self._quest_action(
            quest_id, "reject", "102", 403
        )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "Awaiting Approval"
        )

    # Test unauthorized quest failure
    def test_lifecycle_failure_unauthorized(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")

        self._quest_action(
            quest_id, "fail", "102", 403
        )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "In Progress"
        )

    # Test failure from all permitted statuses
    def test_lifecycle_failure(self):

        for starting_status in (
            "Pending",
            "In Progress",
            "Awaiting Approval"
        ):

            with self.subTest(status=starting_status):

                campaign_id = self._create_campaign(
                    name=f"Campaign {starting_status}"
                )

                quest_id = self._create_quest(campaign_id)

                if starting_status != "Pending":

                    self._quest_action(
                        quest_id, "start", "101"
                    )

                if starting_status == "Awaiting Approval":

                    self._quest_action(
                        quest_id, "submit", "101"
                    )

                self._quest_action(
                    quest_id, "fail", "101"
                )

                quest = self._get_quest(quest_id)

                self.assertEqual(quest["status"], "Failed")
                self.assertIsNone(quest["completed_at"])

    # Test completed quest is a terminal status
    def test_lifecycle_completed_terminal(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "start", "102")
        self._quest_action(quest_id, "submit", "102")
        self._quest_action(quest_id, "approve", "101")

        for action in (
            "start", "submit", "approve", "reject", "fail"
        ):

            with self.subTest(action=action):

                self._quest_action(
                    quest_id, action, "101", 400
                )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "Completed"
        )

    # Test failed quest is a terminal status
    def test_lifecycle_failed_terminal(self):

        quest_id = self._setup_assigned_quest()

        self._quest_action(quest_id, "fail", "101")

        for action in (
            "start", "submit", "approve", "reject", "fail"
        ):

            with self.subTest(action=action):

                self._quest_action(
                    quest_id, action, "101", 400
                )

        self.assertEqual(
            self._get_quest(quest_id)["status"],
            "Failed"
        )

    # Test foreign key enforcement
    def test_integrity_foreign_keys(self):

        connection = database.get_connection()

        try:

            result = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()

            self.assertEqual(result[0], 1)

        finally:
            connection.close()

    # Test quest deletion cascades to assignments
    def test_integrity_quest_cascade(self):

        quest_id = self._setup_assigned_quest()

        response = self.client.delete(
            f"/quests/{quest_id}?requester_id=101"
        )

        self.assertEqual(response.status_code, 200)

        connection = database.get_connection()

        try:

            result = connection.execute("""
                SELECT COUNT(*)
                FROM quest_assignments
                WHERE quest_id = ?
            """, (quest_id,)).fetchone()

            self.assertEqual(result[0], 0)

        finally:
            connection.close()

    # Test campaign deletion cascades to related records
    def test_integrity_campaign_cascade(self):

        quest_id = self._setup_assigned_quest()

        quest = self._get_quest(quest_id)

        campaign_id = quest["campaign_id"]

        connection = database.get_connection()

        try:

            connection.execute("""
                DELETE FROM campaigns
                WHERE campaign_id = ?
            """, (campaign_id,))

            connection.commit()

            for table in (
                "campaign_members",
                "quests",
                "quest_assignments"
            ):

                with self.subTest(table=table):

                    result = connection.execute(
                        f"""
                        SELECT COUNT(*)
                        FROM {table}
                        WHERE campaign_id = ?
                        """,
                        (campaign_id,)
                    ).fetchone()

                    self.assertEqual(result[0], 0)

            # Registered players should remain
            result = connection.execute("""
                SELECT COUNT(*) FROM players
            """).fetchone()

            self.assertEqual(result[0], 4)

        finally:
            connection.close()

    # Test database foreign key consistency
    def test_integrity_foreign_key_check(self):

        self._setup_assigned_quest()

        connection = database.get_connection()

        try:

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            self.assertEqual(len(violations), 0)

        finally:
            connection.close()

if __name__ == "__main__":
    unittest.main()
