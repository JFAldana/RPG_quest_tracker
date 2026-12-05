
from flask import Flask, request
import sqlite3
import database

# Initialize the Flask application
app = Flask(__name__)

# Health check endpoint
@app.route("/health", methods=["GET"])
def health():
    return {"status": "online"}, 200

# Register or update a player
@app.route("/players", methods=["POST"])
def player_register():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    discord_user_id = data.get("discord_user_id")
    display_name = data.get("display_name")

    if not isinstance(discord_user_id, str) or not discord_user_id.strip():
        return {"error": "Discord user ID is required."}, 400

    if display_name is not None and not isinstance(display_name, str):
        return {"error": "Invalid display name."}, 400

    database.register_player(discord_user_id, display_name)

    return {
        "message": "Player registered successfully.",
        "discord_user_id": discord_user_id
    }, 200

# Create a new campaign
@app.route("/campaigns", methods=["POST"])
def campaign_create():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    discord_guild_id = data.get("discord_guild_id")
    name = data.get("name")
    dm_user_id = data.get("dm_user_id")

    required_fields = (discord_guild_id, name, dm_user_id)

    if not all(
        isinstance(field, str) and field.strip()
        for field in required_fields
    ):
        return {"error": "Missing or invalid required fields."}, 400

    try:
        campaign_id = database.create_campaign(
            discord_guild_id,
            name.strip(),
            dm_user_id
        )

        return {
            "message": "Campaign created successfully.",
            "campaign_id": campaign_id
        }, 201

    except sqlite3.IntegrityError as error:

        if "UNIQUE constraint failed" in str(error):
            return {"error": "Campaign already exists."}, 409

        return {"error": "Invalid campaign data."}, 400

    except ValueError as error:
        return {"error": str(error)}, 400

# Retrieve campaigns for a Discord server
@app.route("/campaigns", methods=["GET"])
def campaign_list():

    discord_guild_id = request.args.get("discord_guild_id")

    if not discord_guild_id or not discord_guild_id.strip():
        return {"error": "Discord guild ID is required."}, 400

    campaigns = database.get_campaigns(discord_guild_id)

    return {"campaigns": campaigns}, 200

# Retrieve a specific campaign
@app.route("/campaigns/<int:campaign_id>", methods=["GET"])
def campaign_get(campaign_id):

    campaign = database.get_campaign(campaign_id)

    if campaign is None:
        return {"error": "Campaign not found."}, 404

    return {"campaign": campaign}, 200

# Add a player to a campaign
@app.route("/campaigns/<int:campaign_id>/members", methods=["POST"])
def campaign_member_add(campaign_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    discord_user_id = data.get("discord_user_id")
    requester_id = data.get("requester_id")

    required_fields = (discord_user_id, requester_id)

    if not all(
        isinstance(field, str) and field.strip()
        for field in required_fields
    ):
        return {"error": "Missing or invalid required fields."}, 400

    if database.get_campaign(campaign_id) is None:
        return {"error": "Campaign not found."}, 404

    try:
        database.add_campaign_member(
            campaign_id,
            discord_user_id,
            requester_id
        )

        return {
            "message": "Campaign membership confirmed.",
            "campaign_id": campaign_id,
            "discord_user_id": discord_user_id
        }, 200

    except PermissionError as error:
        return {"error": str(error)}, 403

    except sqlite3.IntegrityError:
        return {"error": "Invalid campaign membership data."}, 400

    except ValueError as error:
        return {"error": str(error)}, 400

# Retrieve campaign members
@app.route("/campaigns/<int:campaign_id>/members", methods=["GET"])
def campaign_member_list(campaign_id):

    if database.get_campaign(campaign_id) is None:
        return {"error": "Campaign not found."}, 404

    members = database.get_campaign_members(campaign_id)

    return {
        "campaign_id": campaign_id,
        "members": members
    }, 200

# Create a new quest
@app.route("/campaigns/<int:campaign_id>/quests", methods=["POST"])
def quest_create(campaign_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    title = data.get("title")
    description = data.get("description")
    requester_id = data.get("requester_id")

    required_fields = (title, description, requester_id)

    if not all(
        isinstance(field, str) and field.strip()
        for field in required_fields
    ):
        return {"error": "Missing or invalid required fields."}, 400

    if database.get_campaign(campaign_id) is None:
        return {"error": "Campaign not found."}, 404

    try:
        quest_id = database.create_quest(
            campaign_id,
            title,
            description,
            requester_id
        )

        return {
            "message": "Quest created successfully.",
            "quest_id": quest_id
        }, 201

    except PermissionError as error:
        return {"error": str(error)}, 403

    except ValueError as error:
        return {"error": str(error)}, 400

    except sqlite3.IntegrityError:
        return {"error": "Invalid quest data."}, 400

# Retrieve visible quests within a campaign
@app.route("/campaigns/<int:campaign_id>/quests", methods=["GET"])
def quest_list(campaign_id):

    requester_id = request.args.get("requester_id")

    if not requester_id or not requester_id.strip():
        return {"error": "Requester ID is required."}, 400

    if database.get_campaign(campaign_id) is None:
        return {"error": "Campaign not found."}, 404

    quests = database.get_quests(
        campaign_id,
        requester_id
    )

    return {
        "campaign_id": campaign_id,
        "quests": quests
    }, 200

# Retrieve a specific quest
@app.route("/quests/<int:quest_id>", methods=["GET"])
def quest_get(quest_id):

    requester_id = request.args.get("requester_id")

    if not requester_id or not requester_id.strip():
        return {"error": "Requester ID is required."}, 400

    quest = database.get_quest(
        quest_id,
        requester_id
    )

    if quest is None:
        return {"error": "Quest not found."}, 404

    return {"quest": quest}, 200

# Delete a quest
@app.route("/quests/<int:quest_id>", methods=["DELETE"])
def quest_delete(quest_id):

    requester_id = request.args.get("requester_id")

    if not requester_id or not requester_id.strip():
        return {"error": "Requester ID is required."}, 400

    try:
        deleted = database.delete_quest(
            quest_id,
            requester_id
        )

        if not deleted:
            return {
                "error": "Quest not found or deletion not permitted."
            }, 404

        return {
            "message": "Quest deleted successfully.",
            "quest_id": quest_id
        }, 200

    except sqlite3.IntegrityError:
        return {"error": "Unable to delete quest."}, 409

# Assign a quest to an individual player
@app.route("/quests/<int:quest_id>/assignments", methods=["POST"])
def quest_assign(quest_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    discord_user_id = data.get("discord_user_id")
    requester_id = data.get("requester_id")

    required_fields = (discord_user_id, requester_id)

    if not all(
        isinstance(field, str) and field.strip()
        for field in required_fields
    ):
        return {"error": "Missing or invalid required fields."}, 400

    try:
        database.assign_quest(
            quest_id,
            discord_user_id,
            requester_id
        )

        return {
            "message": "Quest assigned successfully.",
            "quest_id": quest_id,
            "discord_user_id": discord_user_id
        }, 201

    except PermissionError as error:
        return {"error": str(error)}, 403

    except sqlite3.IntegrityError as error:

        if "UNIQUE constraint failed" in str(error):
            return {"error": "Player already assigned."}, 409

        return {
            "error": "Player must be a member of the campaign."
        }, 400

    except ValueError as error:
        return {"error": str(error)}, 400

# Assign a quest to all campaign players
@app.route("/quests/<int:quest_id>/assignments/party", methods=["POST"])
def quest_assign_party(quest_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    requester_id = data.get("requester_id")

    if not isinstance(requester_id, str) or not requester_id.strip():
        return {"error": "Requester ID is required."}, 400

    try:
        assigned_count = database.assign_quest_to_party(
            quest_id,
            requester_id
        )

        return {
            "message": "Party assignment completed.",
            "quest_id": quest_id,
            "assigned_count": assigned_count
        }, 200

    except PermissionError as error:
        return {"error": str(error)}, 403

    except ValueError as error:
        return {"error": str(error)}, 400

    except sqlite3.IntegrityError:
        return {"error": "Unable to assign quest."}, 400

# Retrieve all players assigned to a quest
@app.route("/quests/<int:quest_id>/assignments", methods=["GET"])
def quest_assignment_list(quest_id):

    requester_id = request.args.get("requester_id")

    if not requester_id or not requester_id.strip():
        return {"error": "Requester ID is required."}, 400

    try:
        assignments = database.get_quest_assignments(
            quest_id,
            requester_id
        )

        return {
            "quest_id": quest_id,
            "assignments": assignments
        }, 200

    except PermissionError as error:
        return {"error": str(error)}, 403

    except ValueError as error:
        return {"error": str(error)}, 400

# Remove a player from a quest
@app.route(
    "/quests/<int:quest_id>/assignments/<discord_user_id>",
    methods=["DELETE"]
)
def quest_unassign(quest_id, discord_user_id):

    requester_id = request.args.get("requester_id")

    if not requester_id or not requester_id.strip():
        return {"error": "Requester ID is required."}, 400

    try:
        removed = database.unassign_quest(
            quest_id,
            discord_user_id,
            requester_id
        )

        if not removed:
            return {"error": "Assignment not found."}, 404

        return {
            "message": "Quest assignment removed.",
            "quest_id": quest_id,
            "discord_user_id": discord_user_id
        }, 200

    except PermissionError as error:
        return {"error": str(error)}, 403

    except ValueError as error:
        return {"error": str(error)}, 400

# Internal helper for quest lifecycle requests
def _handle_quest_transition(quest_id, operation, message):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    requester_id = data.get("requester_id")

    if not isinstance(requester_id, str) or not requester_id.strip():
        return {"error": "Requester ID is required."}, 400

    try:
        operation(quest_id, requester_id)

        return {
            "message": message,
            "quest_id": quest_id
        }, 200

    except PermissionError as error:
        return {"error": str(error)}, 403

    except ValueError as error:
        return {"error": str(error)}, 400

    except sqlite3.IntegrityError:
        return {"error": "Unable to update quest status."}, 400

# Start a quest
@app.route("/quests/<int:quest_id>/start", methods=["POST"])
def quest_start(quest_id):

    return _handle_quest_transition(
        quest_id,
        database.start_quest,
        "Quest started successfully."
    )

# Request quest completion
@app.route("/quests/<int:quest_id>/submit", methods=["POST"])
def quest_submit(quest_id):

    return _handle_quest_transition(
        quest_id,
        database.request_quest_completion,
        "Quest submitted for approval."
    )

# Approve quest completion
@app.route("/quests/<int:quest_id>/approve", methods=["POST"])
def quest_approve(quest_id):

    return _handle_quest_transition(
        quest_id,
        database.approve_quest_completion,
        "Quest completion approved."
    )

# Reject quest completion
@app.route("/quests/<int:quest_id>/reject", methods=["POST"])
def quest_reject(quest_id):

    return _handle_quest_transition(
        quest_id,
        database.reject_quest_completion,
        "Quest completion rejected."
    )

# Declare a quest failed
@app.route("/quests/<int:quest_id>/fail", methods=["POST"])
def quest_fail(quest_id):

    return _handle_quest_transition(
        quest_id,
        database.fail_quest,
        "Quest marked as failed."
    )

# Update shared quest progress
@app.route("/quests/<int:quest_id>/progress", methods=["PATCH"])
def quest_progress_update(quest_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data."}, 400

    requester_id = data.get("requester_id")
    progress = data.get("progress")

    required_fields = (requester_id, progress)

    if not all(
        isinstance(field, str) and field.strip()
        for field in required_fields
    ):
        return {"error": "Missing or invalid required fields."}, 400

    try:
        database.update_quest_progress(
            quest_id,
            progress,
            requester_id
        )

        return {
            "message": "Quest progress updated.",
            "quest_id": quest_id
        }, 200

    except PermissionError as error:
        return {"error": str(error)}, 403

    except ValueError as error:
        return {"error": str(error)}, 400

    except sqlite3.IntegrityError:
        return {"error": "Unable to update quest progress."}, 400

# Start the microservice
if __name__ == "__main__":
    database.initialize_database()

    app.run(
        host="127.0.0.1",
        port=5002,
        debug=False
    )
