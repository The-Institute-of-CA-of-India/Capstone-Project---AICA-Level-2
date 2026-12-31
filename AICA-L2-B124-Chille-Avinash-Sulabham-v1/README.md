# Sulabham v1

For reproducible demo data, test cases, and anonymized live observations, see [test evidence](TEST-EVIDENCE.md).

This submission contains the Windows launchers, application source, PDF reader, [capstone write-up](Sulabham%20v1%20-%20AICA%20Capstone%20Write-up.docx), and synthetic tests. Create a folder named `runtime` alongside this README and place the 64-bit Windows `node.exe` from [Node.js 24](https://nodejs.org/en/download) in it. This release was tested with Node.js 24.24.0. Windows can then run `Start Sulabham.cmd` in sample mode.

The assisted live workflow also requires Python, dependencies from `requirements.txt`, and `runtime/msedgedriver.exe` matching the installed Edge version. Obtain the driver from [Microsoft](https://developer.microsoft.com/en-us/microsoft-edge/tools/webdriver/). The optional temporary sample link also requires `runtime/cloudflared.exe` from the [Cloudflare downloads page](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/). The Tailscale launcher requires an installed Tailscale client.

The application creates its database under `%LOCALAPPDATA%\Sulabham v1`. For a separate demo, set `PRIVATE_UDIN_V2_DATA` to a fresh directory before launch. The submission contains no live database, accounts, reports, or storage keys.

## Test the account flow first

1. Open **Start Sulabham.cmd** and choose **S**. Keep the launcher window open.
2. Open the [administrator console](http://127.0.0.1:8793) and create the administrator account.
3. Open the [member portal](http://127.0.0.1:8792) in an InPrivate window. Register with a username, password of at least six characters, and four-digit personal PIN.
4. In the administrator console, select **Refresh accounts** under **User approvals**. Assign a different four-digit request PIN and click **Approve user**. Give that PIN directly to the user.
5. Sign in on the member portal using the username, password, and personal PIN. Use **Use sample UDINs** and enter the request PIN to submit. Results appear under **My Requests**. **My Account** lets a member change their password or personal PIN. Sample and live requests are stored separately. Member accounts work across both modes.

## Process an ICAI batch

1. Stop sample mode and restart in live mode with **L**. In the administrator console, use your administrator username and password. For an account set up before usernames were added, use **admin** and your existing administrator password. Under **Administrator and ICAI verifier settings**, confirm your full name, Indian mobile number, and email. These are the details of the person who performs the ICAI lookup and receives the OTPs. The username is for this console. Account approvals carry over, with separate sample and live UDIN records.
2. Collect requests from approved members. A member who submits a previously verified UDIN can reuse the saved outcome, original check date, and any explicitly labelled turnover, net worth, or shareholders' funds figures captured in the ICAI result. Members can download those figures in their own report. The source report, evidence reference, and other members' request activity stay with the originating account. The administrator can queue a fresh check where the tender requires it or to capture missing figures.
3. In **Current batch**, choose **Run pending batches**. A separate Microsoft Edge window opens the official form and fills **Others** and your saved verifier details. It enters one UDIN using **Single Verify**, or fills and attaches ICAI’s workbook for a batch of two to ten. If the console asks you to check the form, review what Edge populated and complete any remaining fields. **Prepare manual batch** provides the direct link, copy buttons, and a workbook download for manual use.
4. Review the entries in Edge. Complete the declaration and CAPTCHA, then request, enter, and verify both OTPs directly on ICAI. Once ICAI enables **Verify UDIN**, Selenium submits the matching batch once and clicks **OK** on ICAI’s recognized success message. If ICAI displays an unexpected message or the results do not open, check the Edge window before continuing.
5. On ICAI’s **Document Details** or **Bulk Verify List** page, Selenium saves the PDF under **Downloads → ICAI UDIN Reports**. Sulabham publishes each result when the report exactly matches the UDINs ICAI returned and gives one explicit status per UDIN. When ICAI returns fewer results, Sulabham records **Not verified** for the omitted UDINs. Any approved member can submit one again in a new request. If the report conflicts with the results page, the app keeps the batch open for review.

**Run pending batches** continues through the queue after each successful publication. The app respects your configured batch interval and opens one ICAI window at a time for your declaration, CAPTCHA, and OTP checks. **Stop after this batch** pauses the queue after the current batch, and any result that needs review pauses the queue automatically.

Sample mode uses the Node.js executable placed in the runtime folder. For assisted live ICAI verification, install Python and run `python -m pip install -r requirements.txt` in this folder. This installs Selenium and pypdf. Install Microsoft EdgeDriver in the runtime folder as described above. Set `PRIVATE_UDIN_V2_PYTHON` to the full path to the Python installation if needed. If an Edge update makes the driver incompatible, replace it with Microsoft's matching driver. [Microsoft Edge WebDriver](https://developer.microsoft.com/en-us/microsoft-edge/tools/webdriver/) · [ICAI bulk verification FAQ](https://icai-call-sahayata.icai.org/assets/pdf/UDIN%20FAQ.pdf#page=17)

## Share a temporary sample link

1. Open **Share Sample With a Friend.cmd** and enter your friend's email address in the window. The app starts a separate sample session and prints an HTTPS link and a local administrator address. Share only the HTTPS link.
2. Your friend opens it in a phone or laptop browser, verifies that email with Cloudflare’s one-time code, and selects **Request approval**. They can use a test display name and leave the optional contact fields empty.
3. Open the local administrator address printed in the same window, complete sample administrator setup, refresh **User approvals**, and approve their account. Give them the separately assigned request PIN directly. They can then sign in and submit the built-in sample UDINs.

This link and its sample records last for the current sharing session. Keep the laptop awake and the window open. **Ctrl+C** closes the link. Restarting gives you a new link and a fresh sample session. Live records and the administrator console stay outside the tunnel. [Cloudflare Quick Tunnel documentation](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

## Invite friends privately for ongoing use

The app binds to loopback. For remote use, use **Tailscale Serve** with the member port only, and keep the owner console private. Restrict access to your invited network members. [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)

Install Tailscale and sign in to your personal account. Open **Start Live on Tailscale.cmd** to configure the private member route and start the app. If Tailscale asks you to enable HTTPS, follow its prompt, then open the launcher again if needed. Share the resulting member address with your invited friend. Your administrator address is for the laptop.

The equivalent manual commands are below.

```powershell
tailscale serve --bg http://127.0.0.1:8792
./runtime/node.exe start.mjs https://your-laptop.your-network.ts.net
```

PDF extraction uses PDF.js 6.4.299, included with its Apache 2.0 license under `public/vendor`. The app stores the administrator-approved outcome and its evidence reference, rather than retaining the uploaded file.
