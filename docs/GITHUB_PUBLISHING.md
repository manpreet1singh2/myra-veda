# Publishing from GitHub (optional)

By default this computer publishes each post at its time, so it must be awake then. A laptop often isn't. GitHub mode fixes that for Instagram.

## How it works

1. While your computer is awake, the studio uploads each approved Instagram post that is due in the next 20 hours. Instagram holds an upload for 24 hours.
2. It writes a small list of those uploads to a `publish-queue` branch of your repo. The list holds upload IDs and times. It holds no media and no token.
3. A GitHub Actions job runs a few minutes after each posting time. For each due upload it asks Instagram "still waiting?" and, if so, publishes it.
4. Next time your computer is awake, the studio sees the post is live and records it.

The cloud job keeps no state. If it runs twice, the second run sees the post is already live and does nothing. Your computer never publishes a post it has handed over, so there is only ever one publisher.

## Set it up

Steps 1 to 3 were done on 24 December 2026, in your browser.

1. **The workflow is on GitHub and running.** Its file and the script it runs were added to the repo in the browser (commits `ba4cf27`, `e165d88` and `36a3597`), so GitHub starts it on its schedule. While the studio has handed nothing over, each run finds no `publish-queue` branch, says so and ends in green.
2. **The two secrets are set.** Settings, Secrets and variables, Actions: `IG_ACCESS_TOKEN` holds the token you made and `IG_USER_ID` the account's number. The token expires on **22 February 2027**; [CONNECT_ACCOUNTS.md](CONNECT_ACCOUNTS.md) says how to renew it. A space or line break pasted at either end of a secret is ignored.
3. **They were checked.** Runs #1 and #2 were started by hand (Actions tab, *publish*, **Run workflow**). A run started that way first asks Instagram whose key it holds, and Meta how long the key lasts. Run #2 printed: "The Instagram key works: @myraveda_, 0 of 100 posts used in the last 24 hours. Nothing was published." and "This key expires on 22 February 2027, in 59 days. Put a new one in the secret before then." If a secret is ever missing or wrong, or the key has less than two days left, such a run goes red and says why. Do this again after every token change.
4. **Push the project** from your computer: `./push_to_github.sh`. GitHub already has the two files it needs, but the studio sends its list from this folder, and the repo is your backup.
5. **Hand over.** On your computer, once Instagram is connected there too:

```bash
.venv/bin/python -m myra github setup
```

   It creates the `publish-queue` branch. Then set `publishing.mode: github` in `config/settings.yaml` and restart `./start.sh`. If you have changed the posting times, the command also rewrites the workflow file and tells you to commit and push it.

Nothing is published until step 5 is done and a post you approved has been uploaded. The workflow cannot make posts; it only presses "publish" on uploads the studio made.

## What to know

- **Your computer still has to wake once a day**, long enough to upload the next day's posts.
- **YouTube Shorts and the weekly film** still upload from your computer.
- **Photos and carousels** are handed over the same way. Their pictures go to your public pictures repository when they are uploaded, which can be up to 20 hours before they are posted.
- **Cost.** The job runs 36 times a day with the hourly photos (22 without them), whether or not there is anything to publish. GitHub bills each run as a whole minute at $0.006, so that is about 1,100 minutes or $6.70 a month. A free account gets $12.00 of such minutes a month (2,000 minutes) **for all its private repos together**. On 24 December 2026 your account had used $2.21 of that month's $12.00, and its Actions budget was $0 with "usage blocked": if the allowance runs out, GitHub stops private-repo jobs until the next month and charges nothing. Both figures are on GitHub under Settings, Billing and licensing. To pause this job, disable the *publish* workflow on the Actions tab. A public repo is not charged, but keep this one private: it holds her master face.
- **Timing.** GitHub starts scheduled jobs late at busy times, often by several minutes. A post you reschedule goes out at the next run after its new time.
- **Changing a staged post** (caption, time, reject, regenerate) first removes it from GitHub's list. If GitHub can't be reached, the change is refused and the post stays as it was.
- **Emergency stop** also sets a stop flag on GitHub's list. If GitHub can't be reached, the dashboard says so; then disable the "publish" workflow on GitHub by hand.
- **A failed run emails you.** That is deliberate.

## Status

- **Tested against stand-ins:** a simulated Instagram and a folder standing in for GitHub. 10 tests, including a lost connection, a second run, the stop switch, an unreachable GitHub, a repository with no queue branch yet, the key check, secrets pasted badly, and the push script.
- **Run on GitHub itself, 24 December 2026:** runs #1 and #2 of *publish*, started by hand, each finished in green in under 20 seconds. The key check reached the real Instagram account and Meta gave the key's expiry date (lines quoted above), the look-up found no `publish-queue` branch, and the two publishing steps were skipped.
- **Not run yet:** a real post published from GitHub. That needs the studio on your computer, her face, approved posts and the hand-over in step 5.
