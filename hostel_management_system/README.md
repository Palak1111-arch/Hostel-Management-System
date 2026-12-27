# Hostel Management System

A beginner-friendly hostel administration web application built with Python Flask, SQLite, HTML and CSS.

## Features
- Admin login
- Dashboard summary
- Add, edit, search and delete student records
- Room creation, capacity and occupancy tracking
- Fee payment recording and outstanding balance summary

## Setup (Windows / VS Code)

1. Install Python 3.10 or newer.
2. Open this project folder in VS Code.
3. Open Terminal in VS Code.
4. (Recommended) Create a virtual environment:

   ```bash
   py -m venv venv
   venv\Scripts\activate
   ```

5. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

6. Run the application:

   ```bash
   python app.py
   ```

7. Open `http://127.0.0.1:5000` in your browser.

## Demo admin login
- Username: `admin`
- Password: `admin123`

Change the demo password and Flask secret key before using this beyond a local college demonstration. This starter project is intended for learning and local demonstration, not deployment with real student data.

## Database
The SQLite database file `hostel.db` is created automatically the first time the app runs. It stores admin, room and student records.

## Suggested future improvements
- Change password page
- Student login
- Attendance and leave requests
- Visitor register
- Downloadable fee receipts
- Input validation and audit history
- Production security configuration
