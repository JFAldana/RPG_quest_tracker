
import sqlite3

# Database file name
DATABASE_NAME = "quest_tracker.db"


# Establish a connection to the SQLite database
def get_connection():
    connection = sqlite3.connect(DATABASE_NAME)

    # Enable foreign key constraints
    connection.execute("PRAGMA foreign_keys = ON")

    # Allow records to be accessed by column name
    connection.row_factory = sqlite3.Row

    return connection


# Initialize the database and create tables
def initialize_database():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Players table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS players (
                discord_user_id TEXT PRIMARY KEY NOT NULL,
                display_name TEXT
            )
        """)

        # Campaigns table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS campaigns (
                campaign_id INTEGER PRIMARY KEY AUTOINCREMENT,
                discord_guild_id TEXT NOT NULL,
                name TEXT NOT NULL,
                dm_user_id TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (dm_user_id)
                    REFERENCES players(discord_user_id),

                UNIQUE (discord_guild_id, name)
            )
        """)

        # Campaign membership intersection table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS campaign_members (
                campaign_id INTEGER NOT NULL,
                discord_user_id TEXT NOT NULL,

                PRIMARY KEY (campaign_id, discord_user_id),

                FOREIGN KEY (campaign_id)
                    REFERENCES campaigns(campaign_id)
                    ON DELETE CASCADE,

                FOREIGN KEY (discord_user_id)
                    REFERENCES players(discord_user_id)
                    ON DELETE CASCADE
            )
        """)

        # Quests table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quests (
                quest_id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending',
                progress TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT,

                CHECK (status IN (
                    'Pending',
                    'In Progress',
                    'Awaiting Approval',
                    'Completed',
                    'Failed'
                )),

                FOREIGN KEY (campaign_id)
                    REFERENCES campaigns(campaign_id)
                    ON DELETE CASCADE,

                UNIQUE (quest_id, campaign_id)
            )
        """)

        # Quest assignment intersection table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quest_assignments (
                quest_id INTEGER NOT NULL,
                campaign_id INTEGER NOT NULL,
                discord_user_id TEXT NOT NULL,

                PRIMARY KEY (quest_id, discord_user_id),

                FOREIGN KEY (quest_id, campaign_id)
                    REFERENCES quests(quest_id, campaign_id)
                    ON DELETE CASCADE,

                FOREIGN KEY (campaign_id, discord_user_id)
                    REFERENCES campaign_members(
                        campaign_id, discord_user_id
                    )
                    ON DELETE CASCADE
            )
        """)

        # Save database changes
        connection.commit()

    finally:
        # Close the database connection
        connection.close()

# Register a player in the database
def register_player(discord_user_id, display_name=None):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO players (
                discord_user_id,
                display_name
            )
            VALUES (?, ?)
            ON CONFLICT(discord_user_id)
            DO UPDATE SET
                display_name = COALESCE(
                    excluded.display_name,
                    players.display_name
                )
        """, (discord_user_id, display_name))

        connection.commit()

    finally:
        connection.close()

# Create a new campaign
def create_campaign(discord_guild_id, name, dm_user_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Insert the campaign
        cursor.execute("""
            INSERT INTO campaigns (
                discord_guild_id,
                name,
                dm_user_id
            )
            VALUES (?, ?, ?)
        """, (discord_guild_id, name, dm_user_id))

        # Retrieve the newly generated campaign ID
        campaign_id = cursor.lastrowid

        # Automatically add the DM as a campaign member
        cursor.execute("""
            INSERT INTO campaign_members (
                campaign_id,
                discord_user_id
            )
            VALUES (?, ?)
        """, (campaign_id, dm_user_id))

        connection.commit()

        return campaign_id

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# Retrieve a specific campaign
def get_campaign(campaign_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT *
            FROM campaigns
            WHERE campaign_id = ?
        """, (campaign_id,))

        campaign = cursor.fetchone()

        return dict(campaign) if campaign else None

    finally:
        connection.close()

# Retrieve all campaigns within a Discord server
def get_campaigns(discord_guild_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT *
            FROM campaigns
            WHERE discord_guild_id = ?
            ORDER BY name
        """, (discord_guild_id,))

        return [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()

# Verify whether a user is the campaign DM
def is_campaign_dm(campaign_id, discord_user_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT 1
            FROM campaigns
            WHERE campaign_id = ?
            AND dm_user_id = ?
        """, (campaign_id, discord_user_id))

        return cursor.fetchone() is not None

    finally:
        connection.close()

# Add a player to a campaign
def add_campaign_member(campaign_id, discord_user_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Verify campaign ownership
        cursor.execute("""
            SELECT 1
            FROM campaigns
            WHERE campaign_id = ?
            AND dm_user_id = ?
        """, (campaign_id, requester_id))

        if cursor.fetchone() is None:
            raise PermissionError(
                "Only the campaign DM can add members."
            )

        # Add the player to the campaign
        cursor.execute("""
            INSERT INTO campaign_members (
                campaign_id,
                discord_user_id
            )
            VALUES (?, ?)
        """, (campaign_id, discord_user_id))

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Retrieve all members of a campaign
def get_campaign_members(campaign_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                players.discord_user_id,
                players.display_name
            FROM campaign_members
            INNER JOIN players
                ON campaign_members.discord_user_id
                = players.discord_user_id
            WHERE campaign_members.campaign_id = ?
            ORDER BY players.display_name
        """, (campaign_id,))

        return [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()

# Create a new quest
def create_quest(campaign_id, title, description, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Verify campaign ownership
        cursor.execute("""
            SELECT 1
            FROM campaigns
            WHERE campaign_id = ?
            AND dm_user_id = ?
        """, (campaign_id, requester_id))

        if cursor.fetchone() is None:
            raise PermissionError(
                "Only the campaign DM can create quests."
            )

        # Validate quest information
        if not title.strip() or not description.strip():
            raise ValueError(
                "Quest title and description cannot be empty."
            )

        # Create the quest
        cursor.execute("""
            INSERT INTO quests (
                campaign_id,
                title,
                description
            )
            VALUES (?, ?, ?)
        """, (
            campaign_id,
            title.strip(),
            description.strip()
        ))

        quest_id = cursor.lastrowid

        connection.commit()

        return quest_id

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Retrieve a specific quest
def get_quest(quest_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT quests.*
            FROM quests

            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id

            WHERE quests.quest_id = ?

            AND (
                campaigns.dm_user_id = ?

                OR EXISTS (
                    SELECT 1
                    FROM quest_assignments
                    WHERE quest_assignments.quest_id
                        = quests.quest_id
                    AND quest_assignments.discord_user_id = ?
                )
            )
        """, (quest_id, requester_id, requester_id))

        quest = cursor.fetchone()

        return dict(quest) if quest else None

    finally:
        connection.close()

# Retrieve visible quests within a campaign
def get_quests(campaign_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT quests.*
            FROM quests

            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id

            WHERE quests.campaign_id = ?

            AND (
                campaigns.dm_user_id = ?

                OR EXISTS (
                    SELECT 1
                    FROM quest_assignments
                    WHERE quest_assignments.quest_id
                        = quests.quest_id
                    AND quest_assignments.discord_user_id = ?
                )
            )

            ORDER BY quests.quest_id
        """, (campaign_id, requester_id, requester_id))

        return [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()

# Delete a quest
def delete_quest(quest_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM quests
            WHERE quest_id = ?

            AND campaign_id IN (
                SELECT campaign_id
                FROM campaigns
                WHERE dm_user_id = ?
            )
        """, (quest_id, requester_id))

        deleted = cursor.rowcount > 0

        connection.commit()

        return deleted

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Assign a quest to an individual player
def assign_quest(quest_id, discord_user_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Verify quest ownership and retrieve campaign ID
        cursor.execute("""
            SELECT quests.campaign_id
            FROM quests
            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id
            WHERE quests.quest_id = ?
            AND campaigns.dm_user_id = ?
        """, (quest_id, requester_id))

        quest = cursor.fetchone()

        if quest is None:
            raise PermissionError(
                "Only the campaign DM can assign quests."
            )

        campaign_id = quest["campaign_id"]

        # Assign the quest to the player
        cursor.execute("""
            INSERT INTO quest_assignments (
                quest_id,
                campaign_id,
                discord_user_id
            )
            VALUES (?, ?, ?)
        """, (quest_id, campaign_id, discord_user_id))

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Assign a quest to all current campaign members except the DM
def assign_quest_to_party(quest_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Verify quest ownership
        cursor.execute("""
            SELECT quests.campaign_id
            FROM quests
            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id
            WHERE quests.quest_id = ?
            AND campaigns.dm_user_id = ?
        """, (quest_id, requester_id))

        quest = cursor.fetchone()

        if quest is None:
            raise PermissionError(
                "Only the campaign DM can assign quests."
            )

        campaign_id = quest["campaign_id"]

        # Assign quest to all campaign members except the DM
        cursor.execute("""
            INSERT INTO quest_assignments (
                quest_id,
                campaign_id,
                discord_user_id
            )
            SELECT ?, campaign_id, discord_user_id
            FROM campaign_members
            WHERE campaign_id = ?
            AND discord_user_id != ?
            ON CONFLICT DO NOTHING
        """, (quest_id, campaign_id, requester_id))

        assigned_count = cursor.rowcount

        connection.commit()

        return assigned_count

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Retrieve all players assigned to a quest
def get_quest_assignments(quest_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Verify quest ownership
        cursor.execute("""
            SELECT 1
            FROM quests
            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id
            WHERE quests.quest_id = ?
            AND campaigns.dm_user_id = ?
        """, (quest_id, requester_id))

        if cursor.fetchone() is None:
            raise PermissionError(
                "Only the campaign DM can view all assignments."
            )

        cursor.execute("""
            SELECT
                players.discord_user_id,
                players.display_name
            FROM quest_assignments
            INNER JOIN players
                ON quest_assignments.discord_user_id
                    = players.discord_user_id
            WHERE quest_assignments.quest_id = ?
            ORDER BY players.display_name
        """, (quest_id,))

        return [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()

# Remove a player's quest assignment
def unassign_quest(quest_id, discord_user_id, requester_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Begin transaction before checking permissions
        cursor.execute("BEGIN IMMEDIATE")

        # Retrieve the campaign DM associated with the quest
        cursor.execute("""
            SELECT campaigns.dm_user_id
            FROM quests
            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id
            WHERE quests.quest_id = ?
        """, (quest_id,))

        quest = cursor.fetchone()

        # Verify the quest exists
        if quest is None:
            return False

        # Verify DM authorization
        if quest["dm_user_id"] != requester_id:
            raise PermissionError(
                "Only the campaign DM can remove quest assignments."
            )

        # Remove the player's quest assignment
        cursor.execute("""
            DELETE FROM quest_assignments
            WHERE quest_id = ?
            AND discord_user_id = ?
        """, (quest_id, discord_user_id))

        removed = cursor.rowcount > 0

        connection.commit()

        return removed

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Internal helper for quest status transitions
def _transition_quest_status(
    quest_id,
    requester_id,
    allowed_statuses,
    new_status,
    dm_only=False
):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Begin transaction before checking permissions
        cursor.execute("BEGIN IMMEDIATE")

        # Retrieve quest status and campaign DM
        cursor.execute("""
            SELECT quests.status, campaigns.dm_user_id
            FROM quests
            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id
            WHERE quests.quest_id = ?
        """, (quest_id,))

        quest = cursor.fetchone()

        if quest is None:
            raise ValueError("Quest not found.")

        # Determine whether requester is the DM
        is_dm = quest["dm_user_id"] == requester_id

        # Verify permissions
        if dm_only and not is_dm:
            raise PermissionError(
                "Only the campaign DM can perform this action."
            )

        if not is_dm:
            cursor.execute("""
                SELECT 1
                FROM quest_assignments
                WHERE quest_id = ?
                AND discord_user_id = ?
            """, (quest_id, requester_id))

            if cursor.fetchone() is None:
                raise PermissionError(
                    "You are not assigned to this quest."
                )

        # Validate the current status
        if quest["status"] not in allowed_statuses:
            raise ValueError(
                f"Cannot change quest status from "
                f"{quest['status']} to {new_status}."
            )

        # Update quest status and timestamps
        cursor.execute("""
            UPDATE quests
            SET status = ?,
                updated_at = CURRENT_TIMESTAMP,
                completed_at = CASE
                    WHEN ? = 'Completed'
                    THEN CURRENT_TIMESTAMP
                    ELSE NULL
                END
            WHERE quest_id = ?
        """, (new_status, new_status, quest_id))

        connection.commit()

        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Begin a quest
def start_quest(quest_id, requester_id):

    return _transition_quest_status(
        quest_id,
        requester_id,
        ("Pending",),
        "In Progress"
    )

# Request quest completion
def request_quest_completion(quest_id, requester_id):

    return _transition_quest_status(
        quest_id,
        requester_id,
        ("In Progress",),
        "Awaiting Approval"
    )

# Approve quest completion
def approve_quest_completion(quest_id, requester_id):

    return _transition_quest_status(
        quest_id,
        requester_id,
        ("Awaiting Approval",),
        "Completed",
        dm_only=True
    )

# Reject quest completion
def reject_quest_completion(quest_id, requester_id):

    return _transition_quest_status(
        quest_id,
        requester_id,
        ("Awaiting Approval",),
        "In Progress",
        dm_only=True
    )

# Declare a quest failed
def fail_quest(quest_id, requester_id):

    return _transition_quest_status(
        quest_id,
        requester_id,
        ("Pending", "In Progress", "Awaiting Approval"),
        "Failed",
        dm_only=True
    )

# Update shared quest progress
def update_quest_progress(quest_id, progress, requester_id):

    if not isinstance(progress, str) or not progress.strip():
        raise ValueError("Quest progress cannot be empty.")

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("BEGIN IMMEDIATE")

        # Retrieve quest status and campaign DM
        cursor.execute("""
            SELECT quests.status, campaigns.dm_user_id
            FROM quests
            INNER JOIN campaigns
                ON quests.campaign_id = campaigns.campaign_id
            WHERE quests.quest_id = ?
        """, (quest_id,))

        quest = cursor.fetchone()

        if quest is None:
            raise ValueError("Quest not found.")

        # Verify requester permissions
        if quest["dm_user_id"] != requester_id:

            cursor.execute("""
                SELECT 1
                FROM quest_assignments
                WHERE quest_id = ?
                AND discord_user_id = ?
            """, (quest_id, requester_id))

            if cursor.fetchone() is None:
                raise PermissionError(
                    "You are not assigned to this quest."
                )

        # Only active quests can receive progress updates
        if quest["status"] != "In Progress":
            raise ValueError(
                "Quest must be In Progress to update progress."
            )

        # Update shared progress
        cursor.execute("""
            UPDATE quests
            SET progress = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE quest_id = ?
        """, (progress.strip(), quest_id))

        connection.commit()

        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# Allow database initialization to be tested independently
if __name__ == "__main__":
    initialize_database()
    print("Quest Tracker database initialized successfully.")
