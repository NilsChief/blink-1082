# Setup

## 1. Create the database

You need MariaDB 10.11 or newer, on any machine the app can reach.

1. Open `database/001_create_database.sql` and change the password `change-me`.
2. Run it as an administrator:

   ```
   mariadb -h YOUR_DB_HOST -u root -p < database/001_create_database.sql
   ```

3. Check it with the new user. This should list 14 tables:

   ```
   mariadb -h YOUR_DB_HOST -u blink1082 -p blink1082 -e "SHOW TABLES"
   ```

Don't commit the file with your real password in it.

## 2. Settings

Copy `.env.example` to `.env` and enter the database address and password.

## 3. Run it (from Feature 1 onward)

The app has no code yet, so these steps will not work until Feature 1.

**Docker**

```
sudo chown 1082 data
docker compose up -d --build
```

Then open `http://YOUR_SERVER:8082`.

**LXC**

The simplest way is a Debian LXC container with Docker installed inside it (on Proxmox, turn on the `nesting` feature), then the Docker steps above.

## Your sign

| Setting | Value |
| --- | --- |
| Address | 192.168.1.59 |
| Port | 10001 |
| Adapter serial settings | 9600 baud, 7 data bits, even parity |
