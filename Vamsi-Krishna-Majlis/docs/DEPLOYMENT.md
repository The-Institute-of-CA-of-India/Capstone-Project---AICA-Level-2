> For the current laptop-independent Render setup, use [RENDER.md](RENDER.md). No deployment has been performed. The older laptop/Tailscale option below remains an alternative.

# Private hosting and everyday use

## Personal-device option: your laptop + Tailscale Serve

**Office laptop without administrator access:** read [Windows first use](WINDOWS-FIRST-USE.md) instead. Tailscale on Windows usually requires administrator/IT installation; it is not the default recommendation for that restricted device.

For a personal device where installation is permitted, a low-infrastructure option is running Node on the existing Windows laptop and using **Tailscale Serve**, which provides a bookmarked HTTPS address reachable only from your tailnet. No public listener, domain purchase, cloud database or public registration is needed. You need the Tailscale app signed into the same private account on Windows and iPhone. Verify current Tailscale plan eligibility and terms before choosing it; no current pricing could be independently checked here. OpenAI live usage is separately billed. The demo is free of API charges.

The tradeoff: the laptop must be on, awake, online, signed in and running Node for iPhone access. If you need access while the laptop is off, the same app can run on one small always-on Linux VM with Tailscale Serve. A VM incurs hosting charges and needs your approval before creation. Do not deploy a public origin as a workaround.

These are deployment instructions, not actions already performed. No service was purchased or deployed.

## One-time setup after your approval

1. In GitHub, verify the source repository is **Private**, and restrict collaborators to yourself. Push the reviewed code using your normal authenticated Git workflow. Never commit `.env`. The owner authorised publishing the release branch; independent API visibility verification was unavailable.
2. On Windows install supported Node 24+ and Git. Clone your private repository, for example under `C:\Users\YOURNAME\Apps\Arabic-live-translator`. Run the local setup in README, including a unique password hash and random session secret. Test the free demo first.
3. Install Tailscale on the laptop and iPhone, sign into your private tailnet, and enable MFA on the identity account. Do not invite other users or enable device sharing. Review tailnet access rules; permit only your own devices. Tailscale network identity plus the app password provide two layers of access.
4. In an elevated Windows terminal, run `tailscale serve --bg http://127.0.0.1:3000`. Follow its HTTPS/MagicDNS enablement prompt if needed. Run `tailscale serve status`; it prints your actual `https://DEVICE.TAILNET.ts.net` address. **Use Serve, never Funnel.** Funnel creates public access. Do not enable router port forwarding or bind Node to a public interface. Review current Tailscale Serve documentation before deployment: https://tailscale.com/kb/1312/serve .
5. Edit the server `.env`: set `APP_ORIGIN` to that exact HTTPS origin without a trailing slash; `NODE_ENV=production`; `HOST=127.0.0.1`; `PORT=3000`. Set `OPENAI_API_KEY` only after you approve paid live usage and provider data policies. Use your host's secret manager where available; on the laptop restrict `.env` NTFS permissions to your Windows account and administrators. Do not place the checkout in a publicly synced folder.
6. Restart with `npm start`. Check the terminal for successful startup. Open the exact HTTPS address on Windows and iPhone with Tailscale connected. Confirm a trusted HTTPS certificate, login, working demo and no access from an unauthorised device. Restarting the server invalidates sessions.
7. To start automatically, use Windows Task Scheduler under your account: trigger **At log on**; action executable is the full path to `node.exe`; arguments `--env-file=.env server.js`; **Start in** is the absolute repository directory. Keep the laptop awake while using it. Do not enable parallel task instances. The task must run with filesystem access to your private `.env`.
8. On iPhone Safari, use **Share → Add Bookmark** (or Add to Home Screen); on Windows use the browser's bookmark command. The bookmark contains only the HTTPS address, no password or key. Save the app password in your password manager.

Tailscale manages HTTPS termination; Node stays bound to loopback. Production cookie security and HSTS depend on setting HTTPS `APP_ORIGIN` and `NODE_ENV=production`. Tailnet DNS names may appear in public certificate-transparency logs, so avoid personal/sensitive device names. Website content, microphone audio and credentials are not made public by certificate issuance.

## Each time you use it

1. Keep the laptop on with Majlis running; connect Tailscale on the device you will read from.
2. Open your bookmarked HTTPS address and sign in if prompted.
3. Select **Live microphone · Paid API** and the Kuwaiti/Gulf/general Arabic profile. Check the authorisation box only when the organiser and participants permit audio transmission to the provider.
4. Press **Start translation**. The first time, allow microphone access. The interface shows **Microphone active** while capturing. English subtitles appear as speech turns are interpreted. Adjust subtitle size or switch dark mode as needed.
5. Press **Stop** to turn off capture and keep text temporarily. Meeting Notes allows explicit copy/download; Clear, sign-out, expiry or leaving removes the temporary text. Sign out when finished. No history page or recording is created.

If the live option is disabled, the server key is missing. If permission is denied, allow the microphone in the browser's site settings and start again. If the laptop sleeps, the page is hidden, the iPhone locks, or the network drops, the session stops; return to the visible page and press Start. Stay in the foreground. Each live session is limited to 30 minutes; restart explicitly when it ends. Refreshing or closing the page also clears captions.

On a laptop, this uses **microphone input**, not automatic capture of another application's system audio. A headset can prevent the microphone hearing remote meeting participants; choose an authorised room microphone/speaker arrangement. On iPhone, Safari cannot reliably capture another app's call audio; this is best used for in-room speech or an external meeting speaker. No hidden recording or automatic system-audio workaround is implemented.

## Go-live checks and rollback

Before entering real meetings: verify current API contract, model access, region, pricing and retention; test with consenting speakers; review numerical fidelity and code-switching; test an actual Windows browser and iPhone Safari; verify Stop removes the browser microphone indicator; ensure tailnet access is restricted; set provider project spend alerts and monitor usage. Do not assume alerts enforce a hard budget cap.

To disable: stop Node and run `tailscale serve reset`. Revoke/rotate the provider key if compromised, change the password hash, replace SESSION_SECRET and restart. Nothing here automatically creates cloud resources. No TLS verification or security checks should be disabled to make a deployment work.
