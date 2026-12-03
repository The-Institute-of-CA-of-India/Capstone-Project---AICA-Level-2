# OmniBooks vendor folder - PRIVATE, never ship

| File | Purpose |
|---|---|
| `private_key.pem` | **The** signing key. Anyone who has it can issue licences. Back it up, keep it off customer PCs. |
| `public_key.b64` | Matching public key; a copy is compiled into `OmniBooks\app\licence.py` (`PUBLIC_KEY_B64`). |
| `keygen.py` / `keygen.bat` | Issue licence keys, support tokens and password-reset tokens; verify keys; list the register. |
| `issued_licences.csv` | Register of every key issued (created on first issue). |

## Selling a subscription (per authorised user)

1. Customer installs OmniBooks and uses the 30-day trial (up to 5 users).
2. Customer sends you the **Installation ID** (Licence screen) and the number of users wanted; you invoice them.
3. After payment: `keygen.bat issue --customer "Name LLC" --users 5 --months 12 --install-id XXXX-XXXX-XXXX-XXXX`
   (or just run `keygen.bat` for the interactive menu). Send the printed key or the `.lic` file.
4. Customer pastes it under *Licence* > **Activate**. Works offline. Renewal = issue a new key with a later expiry.
   Adding users = issue a new key with a higher `--users` (same expiry).

Keys bound to an Installation ID only work on that PC. `--any-pc` makes a floating key for cases such as a customer
replacing a laptop (issue it with a short expiry, then a bound one once they send the new ID).

## Support access (instead of a hidden master password)

Customer: *Admin > Support access > Generate request code*, sends you the code + Installation ID.
You: `keygen.bat support --install-id ... --code AB12-CD34-EF56 --hours 4`, enter the token on their login screen
under *Vendor support access*. The session is time-limited, one-time, and every action is logged as `support:` in the
audit log. The customer can revoke it at any time.

## Locked-out administrator

Customer: login screen > *Forgotten administrator password?* > **Generate request code**, sends it + Installation ID.
You: `keygen.bat reset --install-id ... --code ... --user admin`. The customer enters the token and receives a
temporary password that must be changed at once.

## Rotating the key

Only if the private key is lost or leaked: delete `private_key.pem`, run `keygen.bat new-keypair`, paste the new
public key into `app\licence.py`, rebuild and reinstall at every customer, then reissue their keys.
