---
title: Text messages
summary: Connecting a Twilio account so teams can text their members, applying for a toll-free number, choosing which teams can use texts, and what a member agrees to.
kind: How-to
audience: Users holding the Admin role
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-12-25
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/admins/texting/
---

# Text messages

Members of a team can sign up to be texted when the team needs people. One [Twilio](https://www.twilio.com/) account, set up by an administrator, sends the texts for every team on the site, and its owner pays for them. Texting is off until you turn it on, and nothing on a team's pages mentions it before then.

Members can sign up and confirm their numbers now. Sending a deployment by text isn't built yet: deployments still go out by email, phone and radio.

You need to be in admin mode: choose **Switch to admin** from your account menu and enter your code. Everything is in **Admin → Texting**.

## The order to do it in

Twilio won't let a toll-free number text the United States or Canada until it has approved the number ([Twilio's rule](https://www.twilio.com/docs/api/errors/30032)). To approve it, Twilio looks at how people sign up. So the sign-up comes first.

1. In **Admin → Texting**, fill in **Run by** and **Help email**, choose **Sign-ups only**, and click **Save**. People see both before they agree, and so does anyone who opens the public pages.
2. Turn texting on for at least one team under **Teams that can use texts**.
3. In Twilio, upgrade the account from a trial, buy a toll-free number that can send texts, and [apply to have it verified](https://www.twilio.com/docs/messaging/compliance/toll-free/console-onboarding).
4. When Twilio approves the number, fill in the rest, choose **On**, and click **Save**.

Members who signed up while you waited are asked to confirm their number the next time they open their record.

## What Twilio asks for

Three pages on your site answer most of the application. They are open to anyone, signed in or not, while texting is set to **Sign-ups only** or **On**. Copy their addresses from **Addresses Twilio asks for**:

- **Opt-in page** shows the sign-up form, the texts a member gets, and how to stop.
- **Terms of Service** says what the texts are and what they cost.
- **Privacy Policy** says what is kept and who handles it.

Twilio's [list of requirements](https://help.twilio.com/articles/13264118705051) covers the rest: your legal name and address, a website, how many texts you expect to send, and sample messages. Members sign up behind a sign-in, so say that in the application and point to the opt-in page, which shows the same form.

That list asks United States businesses for an EIN. Twilio's [application reference](https://www.twilio.com/docs/messaging/compliance/toll-free/api-onboarding) says a sole proprietor doesn't need a registration number. If the form insists on one, ask Twilio's support before you make one up or borrow another organization's.

## Connect the account

| Setting | Where it is in Twilio |
|---|---|
| **Account SID** and **Auth token** | The account's main page |
| **API key SID** and **API key secret** | API keys. Create a standard key for ECTLogger. Twilio shows the secret once |
| **Phone number** | The toll-free number you bought |

ECTLogger sends with the API key, so you can cancel that key without changing the account's own password. The secret and the token are stored encrypted and never shown again. Leave either box empty to keep the one that is saved.

**Check with Twilio** asks Twilio whether the settings work and the number can send texts. It sends no text. It can't tell whether the number has been approved, which Twilio shows on the number's own page.

**Most texts a month** stops the bill from running away. When the count reaches it, no text goes out until the first of the next month (UTC), confirmation codes included.

## Choose the teams

Under **Teams that can use texts**, turn the switch on for each team that may use them. **Signed up** counts the members who have agreed and confirmed their number. Turning a team off keeps their sign-ups and texts nobody.

## What members agree to

Only the member can sign up, on their own record: see [Get texts from ECTLogger](/docs/operators/your-team-record/#get-texts-from-ectlogger). A team lead can't do it for them, and neither can you. **Okay to text** on a team's roster is a note between teammates and doesn't count.

ECTLogger keeps the words each member saw, when they agreed, and when they stopped. A sign-up ends when the member stops it, changes their number, or leaves the team.

A member who replies **STOP** is blocked by Twilio from every text your number sends, whatever team it is for. Twilio lifts that only when they text **START** from the same phone.

## On a test server

A server with `EMAIL_ENABLED=false` sends no texts either. A copy of the database on a server with a different `SECRET_KEY` can't read the Twilio secrets, so it can't text anyone.

Changes to the settings, and turning a team on or off, are in the [activity log](/docs/admins/activity-log/). The secrets never are.
