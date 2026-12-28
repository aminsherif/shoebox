# Setup

How to put Shoebox on a Fly.io Sprite, connect its services, check it, and look after it. The [README](README.md) explains what
Shoebox does.

On Windows, use **Git Bash**, which comes with Git for Windows. If a script misbehaves there, run it in WSL.

## 1. Install and sign in

```bash
# Once, in PowerShell:   iwr https://fly.io/install.ps1 -useb | iex
# Then in Git Bash:
fly version upgrade          # needs 0.5.39 or later
fly auth login
git clone https://github.com/aminsherif/shoebox && cd shoebox
```

## 2. Set up Tigris

Tigris holds the private archive when Box isn't connected. Do this once.

*Make the bucket*

1. Make a free account at [storage.new](https://storage.new), or sign in at [console.storage.dev](https://console.storage.dev).
2. Go to **Buckets**, then **New bucket**, then **Start fresh**.
3. Pick a name nobody else has, with small letters, digits and dashes only, such as `shoebox-` and some random letters.
   Leave the tier on **Standard**. Leave the bucket **private**, which is how new buckets start.
4. Click **Create bucket**.

*Make a key that opens only that bucket*

5. Go to **Access Keys**, then **Create New Access Key**. If it asks for an endpoint, keep **Default**.
6. Name it `shoebox`, choose **ReadWrite** and choose only your new bucket. Click **Create**, and leave the page open. The
   secret is shown once.
7. Optional but better: open the key's details and turn **Default allowed operations** off, so it can do nothing outside
   that bucket.

*Give it to the Fly.io gateway, not to Shoebox*

8. In the Fly.io dashboard choose your organization, then **Sprites**, **Connectors**, **Add connector**, **Tigris**.
9. Paste the access key ID and the secret there. They don't go in this repo, on the Sprite, in a command or in chat.
10. Open the connector's access settings. Turn **Allow all sprites** off, set **Name Prefix** to exactly `shoebox-main`, leave
    the labels empty, and save.
11. Leave endpoint restrictions off. Shoebox reads the bucket's list once after an Undo or before moving to Box, and a
    restricted connector refuses lists.

## 3. Set up Gemini

1. Make a free key at [Google AI Studio](https://aistudio.google.com/apikey).
2. In the Fly.io dashboard choose your organization, then **Sprites**, **Connectors**, **Add connector**, **Gemini**, and paste the
   key there. It doesn't go in this repo, on the Sprite, in a command or in chat.
3. Open the connector's access settings. Turn **Allow all sprites** off, set **Name Prefix** to exactly `shoebox-main`, leave
   **Sprite Labels** empty, and save.

Grandma's copy is called `grandma-review` and has the same label as the main Sprite, so a label or "Allow all sprites" would let
it in. Without Gemini, the samples and the rough guesses still work.

## 4. Deploy

The bucket's name is not a secret. The script remembers it, so later a plain `bash scripts/deploy.sh` is enough.

```bash
git pull
SHOEBOX_BUCKET=your-bucket-name bash scripts/deploy.sh
```

The script makes the Sprite if it isn't there, copies the code, sets a spend limit and starts it. The first time, it prints the
owner's passcode once, so save it. Step 6 of its output should say "Tigris is connected and the bucket … answers". Later deploys
keep the same passcode. For a new one: `SHOEBOX_NEW_PASSCODE=1 bash scripts/deploy.sh`

After a deploy that changes the program, batches from before it can no longer be undone.

## 5. Smoke test

This takes a few minutes. It scans one test photo and undoes it. The test files stay in the bucket.

```bash
bash scripts/smoke.sh
```

Look for these lines:

- `Tigris took the raw capture and the finished copy`
- `a stranger gets 403 from …` (any 4xx number is fine: the bucket is private)
- `the copy is told it may not use tigris`
- `same tigris address: main gets 200, the copy gets 403`
- `Everything passed.`

If something fails, the details are in the `smoke-output` folder.

Photos scanned while nothing was connected are still waiting. Sign in and press **Try now** to send them.

## 6. Safety proof

Run it after deploying. It needs at least one saved family photo, because it makes Grandma's copy if there isn't one. It uses
her copy if there is one and leaves it alone, or makes one and removes it. It asks for the owner's passcode and changes no photo.

```bash
bash scripts/prove.sh
git add demo/safety-proof.log demo/safety-proof.json && git commit -m "Safety proof from the live site" && git push
bash scripts/deploy.sh       # shows the result on the sample of Grandma's page
```

The log leaves out the bucket's name, stored files, connector IDs and her private link. It is saved also when something fails,
but the page only shows a pass. Then check each connector's settings by eye once more, as in "Set up Tigris", point 10, for
Gemini as well as Tigris.

## 7. The weekly check (optional)

It wakes the Sprite on Sundays, prepares up to three questions for Grandma, and lets it fall asleep again. The **Run it now**
button on the page works without it. It needs a Sprites API token with full rights, since Fly.io refuses restricted ones here.
The script asks for it, uses it from your computer and forgets it. Don't put it on the Sprite.

```bash
bash scripts/weekly.sh            # Sundays at 9:17 in Addis Ababa. SHOEBOX_WHEN and SHOEBOX_ZONE change that
bash scripts/weekly.sh status     # and "off" to remove it
```

Fly.io may copy a schedule along with a Sprite. On Grandma's copy the command stops at once, and the copy's server refuses it
too, but the copy would still wake for a moment each week. End her link when she is done.

## 8. Box (optional)

Connect Box in the same place, with the same Name Prefix `shoebox-main`. **Leave the Tigris connector in place.** Then open the
page and sign in.

- New files go to Box from then on.
- Shoebox copies everything from Tigris into the same folders in Box and shows how many are left. If it stops, open the page
  again and it goes on from there.
- A photo gets its Box link only once its file is really in Box. Until then Shoebox still remembers where it is in Tigris.
- Nothing is removed from Tigris. Once the page says "Everything in Tigris is now in Box too", keeping it is up to you.

If Box is connected but not answering, photos wait for Box. They don't go to Tigris instead.

## Money

Deploy sets a spend limit of $3.50 a month on the main Sprite, since going over $5 bills the whole month. That limit does not
cover Grandma's copy, so press **End the link** when she is done. Both sleep when nobody is on the page. If the main Sprite
stops because of its limit, the demo goes down with it, so look now and then:

```bash
fly sprites spend-limit shoebox-main
```

To raise it: `SHOEBOX_SPEND=4.50 bash scripts/deploy.sh`

## Staying in the Tigris free tier

The free tier is 5 GB and 10,000 writes or lists a month. Shoebox stops by itself at **4 GB** and **8,000**, and the page says so.
Photos then wait on the Sprite. One photo is two or three writes, saving never lists the bucket, and visitors can fill at most
60 files. Undo can't turn these counts back. Shoebox only counts its own requests, so keep other things out of this account.

## If Undo had to fork

If smoke.sh says "Undo by fork", each Undo makes a new main Sprite from the earlier checkpoint, and the old address sends
people to the new one. The names swap between `shoebox-main` and `shoebox-main-b`. Then:

- Deploy and test the Sprite you are on now: `SHOEBOX_MAIN=shoebox-main-b bash scripts/deploy.sh`, and the same in front of
  `smoke.sh`. The connector prefix `shoebox-main` already covers both names.
- Don't delete the old Sprite while people have its link. The next Undo replaces it.
- Once the demo link is shared, avoid Undo until judging is over, so the address stays the same.
