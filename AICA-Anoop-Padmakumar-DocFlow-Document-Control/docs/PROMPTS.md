# Prompts used (AI-assisted build)

The solution was built in a long conversation with Claude. The author supplied business requirements as
plain-language prompts and tested every build by using it as different users. Representative prompts, in the
author's own words (shortened where marked):

| # | Stage | Prompt (author's words) |
|---|---|---|
| 1 | Rejection routing | "Rejected document should go to mostly procurement department, or in some cases accounts department. In extremely rare cases it can go to division also. The DC can have the option to choose where it goes and sits. But since DC is not responsible, it should go out from him. In cases where DC is responsible, it can be assigned to him itself and it can continue to show pending. Assignment is important." |
| 2 | Usability | "This could be avoided by making the Complete button inactive till all required fields are filled, and a prompt can be given indicating that these are remaining, do it, and then only you can proceed." |
| 3 | Visibility | "Civil or Stores need not see, but Procurement, Accounts, GM can see. Other departments like Admin or HR also need not see." |
| 4 | Look and feel | "The color theme of the application should focus more on subtle colors like ash, grey, and some blue or green very close to ash and grey. The design shall be modern and chic. Reports should track what and where things are. Use latest Microsoft look and feel." |
| 5 | Approval by amount | "Can we have a setting in the workflow based on amount? Say, all amounts till 500 OMR can be certified by DC and Stores, and then it will go to accounts. More than 500, but less than 1000 will go to Division Coordinator and he can pass it, more than 1000 has to go to Division Manager. Something like this, which is configurable." |
| 6 | Capstone packaging | "Change the look and feel to something like attached image, use Streamlit. Make an EXE file. Make it ready to be uploaded to GitHub. Advise me how to do the demo." |

## How the AI was directed

1. The author states the business rule; Claude proposes the design in a table and asks only when a wrong guess is costly.
2. Claude writes the code and its tests; the author tests like a user and reports what he sees (often with screenshots).
3. Rules the author set once and Claude followed throughout: answers in tables, consultant perspective with
   international standards, test every user role, do not patch when told to hold.
4. Every change ends with the full automated test suite passing before delivery.
