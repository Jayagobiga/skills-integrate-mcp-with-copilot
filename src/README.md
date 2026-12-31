# Mergington High School Activities API

A super simple FastAPI application that allows students to view and sign up for extracurricular activities.

## Features

- View all available extracurricular activities
- Teacher login for adding and removing participants
- Public read-only activity and participant lists

## Getting Started

1. Install the dependencies:

   ```
   pip install fastapi uvicorn
   ```

2. Create an assigned teacher login. The command prompts for a username and password without echoing the password. It writes a salted PBKDF2 password hash to a local credentials file excluded from Git:

   ```
   python -m src.manage_teachers
   ```

   Set `TEACHER_CREDENTIALS_FILE` to use a different file path. Restart the application after changing teacher credentials.

3. Run the application:

   ```
   uvicorn src.app:app --reload
   ```

   For local HTTP development, set `COOKIE_SECURE=false` in the environment. Keep the secure-cookie default for HTTPS deployments.

4. Open your browser and go to:
   - API documentation: http://localhost:8000/docs
   - Alternative documentation: http://localhost:8000/redoc

## API Endpoints

| Method | Endpoint                                                          | Description                                                          |
| ------ | ----------------------------------------------------------------- | -------------------------------------------------------------------- |
| GET    | `/activities`                                                     | Get activities and participants (public)                             |
| GET    | `/auth/session`                                                   | Check whether the current browser has a teacher session               |
| POST   | `/auth/login`                                                      | Log in with a teacher username and password                           |
| POST   | `/auth/logout`                                                     | Log out the current browser                                           |
| POST   | `/activities/{activity_name}/signup?email=student@mergington.edu` | Add a participant (teacher login required)                            |
| DELETE | `/activities/{activity_name}/unregister?email=student@mergington.edu` | Remove a participant (teacher login required)                      |

Teacher passwords must be at least 12 characters. Teacher sessions are held in memory and expire after eight hours. Restarting the server clears active sessions. A multi-worker deployment needs a shared session store.

## Data Model

The application uses a simple data model with meaningful identifiers:

1. **Activities** - Uses activity name as identifier:

   - Description
   - Schedule
   - Maximum number of participants allowed
   - List of student emails who are signed up

2. **Students** - Uses email as identifier:
   - Name
   - Grade level

All data is stored in memory, which means data will be reset when the server restarts.
