# Finclose Compass

Use Case : Financial Close Task Management (Lovable)
Build a simple Task Management App for a listed entity “AI Age” to allocate tasks to team members and track them, with backend database support for saving user and task details. Create a Login Page for Authorisation so that user needs to enter their email id and password to login to the app. Also add sign up option. The first user to sign in will be admin user by default. The admin shall be able to add employees and also email id of employee. The employee should sign in with the id entered by admin. The employee should be able to see and edit pending task allocated to him only and not to other employees. Only admin gets access to entire employee dashboard. Any other email id other than ones added by admin shall not be allowed the signup. Save all details of sign in and sign up in database.
Add Visual Dashboard, Team Member Wise, Task Wise, Analytics. Add Roles like Financial Controller, Manager, General Accountant, Cost Accountant, Treasury Ops, etc in drop down for admin. Also add list of few tasks which are generally done at any listed entity for financial close for admin with option of adding more tasks.
Do not apply strong password check
Do not apply email verification on new signup. signup person should be able to login immediately

This project was built with [Lovable](https://lovable.dev).

**Live app**: https://finclose-compass.lovable.app

## Build with Lovable

Continue developing this project in the [Lovable editor](https://lovable.dev/projects/f6fc30dc-1454-4ce1-8ca1-fe574c866d4b).

- **Ship faster**: describe what you want to build and Lovable handles the code.
- **Stay in sync**: every change made in Lovable is committed straight to this repository.
- **Full ownership**: this code is yours. Push to `main` on GitHub and your changes sync back into Lovable, ready for your next prompt.

## Development

Prefer working locally? You need Node.js and npm — [install with nvm](https://github.com/nvm-sh/nvm#installing-and-updating).

```sh
git clone <this-repository-url>
cd <repository-name>
npm i
npm run dev
```
