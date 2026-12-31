from getpass import getpass

from src.auth import hash_password, load_teacher_credentials, write_teacher_credentials


def main() -> None:
    username = input("Teacher username: ").strip()
    if not username:
        raise SystemExit("Username cannot be empty.")

    password = getpass("Assigned password: ")
    if not password:
        raise SystemExit("Password cannot be empty.")
    if len(password) < 12:
        raise SystemExit("Password must be at least 12 characters.")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")

    teachers = load_teacher_credentials()
    teachers[username] = hash_password(password)
    write_teacher_credentials(teachers)
    print(f"Credentials saved for {username}.")


if __name__ == "__main__":
    main()
