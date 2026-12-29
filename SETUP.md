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

Tigris holds the private archive when Box isn't connected. Do this once. If you already have it, **leave it in place**: files from
before Box are still there, and the safety proof uses one.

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

## 4. Set up Box

Shoebox keeps the family's photos in Box whenever it is connected. The connector can reach the **whole Box account**, so use one that
holds nothing but Shoebox. A free one is enough.

1. In the Fly.io dashboard choose your organization, then **Sprites**, **Connectors**, **Add connector**, **Box**, and sign in to Box.
2. Open the connector's access settings. Turn **Allow all sprites** off, set **Name Prefix** to exactly `shoebox-main`, leave
   **Sprite Labels** empty, and save.

If there were files in Tigris already, open the page and sign in once Box is connected. Shoebox copies the family's files into the same
folders in Box and shows how many are left. If it stops, open the page again and it goes on from there. Nothing is removed from Tigris.
Visitors' old scans are not copied.

If Box is connected but not answering, photos wait for Box. They don't go to Tigris instead.

## Set up Deepgram (optional)

It writes out Grandma's voice notes. Only the main Sprite asks it, and only when you press **Fetch the fixes** or **Transcribe it now**. In
**Sprites**, **Connectors**, add **Deepgram** with an API key from [Deepgram](https://deepgram.com). In its access settings turn **Allow all
sprites** off, set **Name Prefix** to exactly `shoebox-main` and leave **Sprite Labels** empty. Without it she can still record, and you can
listen and write the words yourself.

## Set up Pinecone (optional)

It adds "Find photos like this" and the search box. It sends the captions, names, dates and clues of the family's finished photos, in words, to
your own Pinecone project. No picture and no family year goes there.

1. Make a free account at [Pinecone](https://www.pinecone.io) and an API key in it. Don't make an index: Shoebox does that.
2. In the Fly.io dashboard choose your organization, then **Sprites**, **Connectors**, **Add connector**, **Pinecone**, and paste the key there.
   It doesn't go in this repo, on the Sprite, in a command or in chat.
3. Open the connector's access settings. Turn **Allow all sprites** off, set **Name Prefix** to exactly `shoebox-main`, leave
   **Sprite Labels** empty, and save.
4. After deploying (next section), run `bash scripts/pinecone.sh`. It makes the index `shoebox-photos` (free plan, AWS us-east-1), sends the
   descriptions and tries one search.

The network policy stays deny-all. An index has an address of its own at Pinecone, but the Sprite never needs it: the gateway takes
`/indexes/shoebox-photos/...` and [finds that address itself](https://fly.io/sprites/ecosystem/). Pinecone makes the vectors too, with its
hosted model `llama-text-embed-v2`.

If the script says that making the index is refused, make it in Pinecone's console: name `shoebox-photos`, the model `llama-text-embed-v2`, field map
`text`, AWS us-east-1. Then run the script again. The connector can't delete an index. That is done in the console too.

## 5. Deploy

The bucket's name is not a secret. The script remembers it, so later a plain `bash scripts/deploy.sh` is enough.

```bash
git pull
SHOEBOX_BUCKET=your-bucket-name bash scripts/deploy.sh
```

The script makes the Sprite if it isn't there, copies the code, sets a spend limit and starts it. The first time, it prints the
owner's passcode once, so save it. Step 6 of its output should say "Box is connected, so Shoebox will use Box". Later deploys
keep the same passcode. For a new one: `SHOEBOX_NEW_PASSCODE=1 bash scripts/deploy.sh`

After a deploy that changes the program, its pages, the samples or the saved proof, batches from before it can no longer be undone.
Otherwise Undo would take the deploy back too.

## 6. Smoke test

This takes a few minutes. It scans one test photo and undoes it. The test photo's two files stay in Box, under `Raw captures` and
`Finished/1930s`, and an undo note under `Undo history`. Delete them in Box if you like.

```bash
bash scripts/smoke.sh
```

Look for these lines:

- `Box took the raw capture and the finished copy`
- `the copy is told it may not use box`, and the same for `tigris`
- `same box address: main gets 200, the copy gets 403`
- `Everything passed.`

If something fails, the details are in the `smoke-output` folder.

Photos scanned while nothing was connected are still waiting. Sign in and press **Try now** to send them.

## 7. Use Box

*Put up the public shelf, once*

```bash
bash scripts/samples.sh
```

It uploads the 12 samples to `Shoebox/Public samples` and should say "12 of 12 samples are in Box and match the copies here". It also puts
their dated copies in `Finished`, by decade, with an `Archive Index.md` and a `Needs Grandma.md`. **Run it again after updating from an
older version.** Until then, **Inside Box** on the front page calls those parts a saved copy. If somebody edits one of the two files in Box,
the page also falls back to the saved copy.
Running it again uploads nothing twice. Put nothing else in that folder. Visitors would never see it, but it doesn't belong there. The
page looks at the shelf again after at most ten minutes.

*Start the family timeline*

Sign in and press **Sync from Box** under "Family years". That makes `Family timeline.md` and `Family record.md` in the Shoebox folder.
To change a year, edit the timeline in Box and keep its shape: one `- Name: year` on a line, under `## Births` or `## Weddings`. Then
press **Sync from Box** again, look at the changes and accept them. New dates it suggests are in the list below, for you to accept or
dismiss. If the page says the file was changed in Box, sync before you change years in Shoebox, or those wait. Don't write in
`Family record.md`: Shoebox replaces it.

*The other two files*

`Needs Grandma.md` and `Archive Index.md` appear with the next photo you save, or when you press **Sync from Box**. Share `Needs Grandma.md` with a
relative in Box if you like. Once somebody changes one of them, Shoebox leaves it alone. Rename it in Box and sync to get a fresh one.

*Check that Box alone is enough*

This rebuilds the catalog from Box in a temporary folder on the Sprite and throws it away again. It changes nothing and uses no AI.

```bash
fly sprites exec -s shoebox-main -- bash -lc 'cd /home/sprite/shoebox && .venv/bin/python -m shoebox sync --from-box --check'
```

On a new Sprite, after deploying and connecting Box, run it without `--check`. Photos that are in the catalog already are left alone.

*Show judges the real folder (optional)*

In Box, open `Shoebox/Public samples`, press **Share**, and make a link for people with the link, view only. **Share only that folder.** The ones
beside it hold the family's photos and years. Then:

```bash
SHOEBOX_PUBLIC_BOX_URL=https://app.box.com/s/your-link bash scripts/deploy.sh      # "none" takes it away again
```

The page then shows **View the real Box folder** right under the first photo, and a link in the 60-second tour. Shoebox never makes such a link by itself.

*Date photos from Box*

Press **Date the whole folder** to have up to ten dated in one batch, or open them one by one. Put JPEG, PNG or WebP photos of up to 8 MB in `Shoebox/To date`. The page makes the folder when you sign in. It looks there when you open
it and when you press **Look again**, and never by itself. Shoebox can't move them out afterwards, so it remembers which are done. You can
delete those in Box. HEIC photos from an iPhone have to be exported as JPEG first.

## 8. Safety proof

*Only the connectors, changing nothing*

```bash
bash scripts/prove.sh --connectors-only
```

This asks Gemini, Box, Pinecone and Tigris from the main Sprite, and also from Grandma's copy if there is one. It only reads: no passcode, no
Undo, no checkpoint, no copy made and no deploy. Without a copy it records the main Sprite only, and says so. To test her side too, press
**Ask Grandma** on the page first, run it, and then end her link. It saves `demo/connectors-proof.log` and `.json` beside the whole proof, which
stays as it is. Commit both files and deploy when you like, and the page shows them with their own date.

*The whole proof*

Run it after deploying. It needs at least one family photo saved since Box was connected. Press **Finish it** on the page first if a batch
is open. It asks for the owner's passcode and changes no photo. It opens an empty batch and undoes it, so the site restarts once. It uses
Grandma's copy if there is one and leaves it alone, or makes one and removes it.

```bash
bash scripts/prove.sh
git add demo/safety-proof.log demo/safety-proof.json && git commit -m "Safety proof from the live site" && git push
bash scripts/deploy.sh       # shows the result on the sample of Grandma's page
```

It shows that Gemini, Tigris, Box and, if it is connected, Pinecone refuse her copy, that an untouched original in Box is the same after an Undo, and that Box refuses a
second file with the same name (409). The log leaves out the bucket's name, stored files, connector IDs and her private link. It is saved also when something fails,
but the page only shows a pass. Then check each connector's settings by eye once more, as in "Set up Tigris", point 10, for
Gemini, Box and Pinecone as well as Tigris.

## 9. The weekly check (optional)

It wakes the Sprite on Sundays, prepares up to three questions for Grandma, and lets it fall asleep again. The **Run it now**
button on the page works without it. It needs a Sprites API token with full rights, since Fly.io refuses restricted ones here.
The script asks for it, uses it from your computer and forgets it. Don't put it on the Sprite.

```bash
bash scripts/weekly.sh            # Sundays at 9:17 in Addis Ababa. SHOEBOX_WHEN and SHOEBOX_ZONE change that
bash scripts/weekly.sh status     # and "off" to remove it
```

Fly.io may copy a schedule along with a Sprite. On Grandma's copy the command stops at once, and the copy's server refuses it
too, but the copy would still wake for a moment each week. End her link when she is done.

*A page that opens at once (optional)*

A sleeping Sprite takes a few seconds to answer its first request, and nothing on the Sprite can be faster than that. `docs/index.html` is a
small page for GitHub Pages, which never sleeps. It shows what Shoebox is, wakes the Sprite, and goes on to the live site when it answers.
On GitHub, open the repository's Settings, Pages, choose "Deploy from a branch", then `main` and `/docs`. The address is then
`https://aminsherif.github.io/shoebox/`. Add `#live` to go straight to the photo for the live run. It starts only when somebody presses the button. If you deploy your own, change the address in that file.

## 10. Two Sprites (optional)

This keeps strangers off the Sprite with the family's photos. Deploy as usual first, and press **Finish it** if a batch is open: undoing a
batch from before the split takes the split back.

```bash
bash scripts/deploy-split.sh          # makes shoebox-web, checks it, and leaves shoebox-main open
bash scripts/deploy-split.sh close    # makes shoebox-main private, after checking again
```

- After `close`, **the old address stops working for the public.** If you have shared or submitted it, keep it open or change the link.
- You open the box at `shoebox-main`'s own address: Fly.io asks you to sign in, and then Shoebox asks for the passcode.
- Grandma's copy was public through the same grant, so the script makes one for her copy alone. Try her link once.
- `smoke.sh` and `prove.sh` need the open address. Run `bash scripts/deploy-split.sh open` before them, and `close` afterwards.
- Run `deploy-split.sh` again after each `deploy.sh`. If the needed packages changed, the deny-all policy blocks the download. Allow it for a
  moment in the dashboard. The script puts deny-all back.
- `shoebox-web` has a spend limit of its own, $1.50 a month. `SHOEBOX_WEB_SPEND` changes it.

The commands follow Fly.io's documentation but haven't been run on Fly.io yet. If a step fails, the script stops before it closes anything.

## Money

Deploy sets a spend limit of $4.50 a month on the main Sprite, since going over $5 bills the whole month. That limit does not
cover Grandma's copy, so press **End the link** when she is done. Both sleep when nobody is on the page. If the main Sprite
stops because of its limit, the demo goes down with it, so look now and then:

```bash
fly sprites spend-limit shoebox-main
```

To set another: `SHOEBOX_SPEND=3.50 bash scripts/deploy.sh`. Each deploy goes back to $4.50 unless you say so.

## Staying in the Tigris free tier

The free tier is 5 GB and 10,000 writes or lists a month. Shoebox stops by itself at **4 GB** and **8,000**, and the page says so.
Photos then wait on the Sprite. One photo is two or three writes, saving never lists the bucket, and visitors' photos don't go
there. Undo can't turn these counts back. Shoebox only counts its own requests, so keep other things out of this account.

## If Undo had to fork

If smoke.sh says "Undo by fork", each Undo makes a new main Sprite from the earlier checkpoint, and the old address sends
people to the new one. The names swap between `shoebox-main` and `shoebox-main-b`. Then:

- Deploy and test the Sprite you are on now: `SHOEBOX_MAIN=shoebox-main-b bash scripts/deploy.sh`, and the same in front of
  `smoke.sh`. The connector prefix `shoebox-main` already covers both names.
- Don't delete the old Sprite while people have its link. The next Undo replaces it.
- Once the site link is shared, avoid Undo in this case, so the address stays the same.
