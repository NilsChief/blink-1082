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

## 3. Run it

As root, in the project folder on the Debian server:

```
mkdir -p data
chown 1082 data
docker compose up -d --build
```

Then open `http://YOUR_SERVER:8082`. If the page says the database isn't available, open Admin, enter the database location and choose "Test and switch".

**LXC**

The simplest way is a Debian LXC container with Docker installed inside it (on Proxmox, turn on the `nesting` feature), then the Docker steps above.

## Your sign

| Setting | Value |
| --- | --- |
| Address | 192.168.1.59 |
| Port | 10001 |
| Adapter serial settings | 9600 baud, 7 data bits, even parity |

The adapter accepts one connection at a time, so close any other BetaBrite program before you send.

### First test

1. On the Signs page, add your sign with the address and port above.
2. Choose "Test connection". This only reads from the sign.
3. On the Messages page, type a short text and choose "Save and send". This replaces the message in the sign's file A.

| Result | What to check |
| --- | --- |
| Confirmed | The sign reported that it received the message without errors. |
| Sent, unconfirmed | The sign didn't answer. Look at the sign. If the text is there, sending works. If not, check the adapter's serial settings and the cable. |
| Failed, no answer or refused | Check the address and port, and close other programs that use the sign. |
| Failed, sign did not accept the command | Shorten the message, or use "Set up memory" on the Signs page. It erases everything stored on the sign. |

If something goes wrong, the Update log page has the details, and so does `data/logs/blink.log`.

### Pictures and test cards

Pictures are stored in the sign's memory, so choose "Set up memory" on the Signs page once before you send one. That erases everything stored on the sign, and each message with pictures erases it again.

Test cards on the Signs page show fonts, colors, accents, symbols and a picture, so you can see what your sign supports.

### Modules and playlists

1. On the Modules page, add a module, such as Weather, and check its preview. The weather comes from Open-Meteo and the news from Google News, so the server needs internet access.
2. On the Playlists page, enter a name, add modules and messages in the order you want, and choose "Save and start".

The app sends only what changed. Sending a single message stops the playlist. To write your own module, see [backend/modules/README.md](../backend/modules/README.md).

### Alerts and schedules

- An alert on the Alerts page takes over the sign until it ends or you end it. It works without the sign's memory. The page also shows how to send alerts from Home Assistant.
- The Schedules page starts and ends playlists, keeps the sign dark in quiet hours and sets the sign's clock. Times follow `TZ` in `.env`.

Other programs can send an alert with one request. Leave out `sign_id` to reach every sign:

```
curl -X POST http://YOUR_SERVER:8082/api/alerts -H "Content-Type: application/json" -d '{"text": "Door open", "minutes": 5, "beep": true}'
```
