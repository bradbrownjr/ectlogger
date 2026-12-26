---
title: Text messages
summary: Connecting a Twilio account so teams can text their members, registering a phone number, choosing which teams can use texts, and what a member agrees to.
kind: How-to
audience: Users holding the Admin role
owner: KC1JMH
revised: 2026-12-26
review_by: 2027-12-25
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/admins/texting/
---

# Text messages

Members of a team can sign up to be texted when the team needs people. One [Twilio](https://www.twilio.com/) account, set up by an administrator, sends the texts for every team on the site, and its owner pays for them. Texting is off until you turn it on, and nothing on a team's pages mentions it before then.

Team leads choose whether to text people each time they open or change a deployment: see [Text people](/docs/team-leads/deployments/#text-people).

You need to be in admin mode: choose **Switch to admin** from your account menu and enter your code. Everything is in **Admin → Texting**.

## The order to do it in

Twilio won't deliver texts to the United States from an ordinary local number until the number is registered ([error 30034](https://www.twilio.com/docs/api/errors/30034)), and the review looks at how people sign up. So the sign-up comes first.

1. In **Admin → Texting**, fill in **Run by** and **Help email**, choose **Sign-ups only**, and click **Save**. People see both before they agree, and so does anyone who opens the public pages.
2. Turn texting on for at least one team under **Teams that can use texts**.
3. In Twilio, upgrade the account from a trial, buy a number, and register it. See [Which number to buy](#which-number-to-buy).
4. When Twilio approves the registration, fill in the rest, choose **On**, and click **Save**.
5. Tell Twilio where to send replies. See [Replies](#replies).

Members who signed up while you waited are asked to confirm their number the next time they open their record.

## Which number to buy

| You are | Buy | Register it as |
|---|---|---|
| One person, with no EIN | A local number | A [Sole Proprietor](https://www.twilio.com/docs/messaging/compliance/a2p-10dlc/direct-sole-proprietor-registration-overview). Twilio says this is for individuals and hobbyists |
| An organization with an EIN | A local number | A [Low-Volume Standard](https://www.twilio.com/docs/messaging/compliance/a2p-10dlc) brand |

A Sole Proprietor registration allows one number and about 3,000 text segments a day. A long text is sent as several segments. In December 2026 Twilio [charged](https://help.twilio.com/articles/1260803965530) $4.50 once to register, $15 once for the review and $2 a month, plus the number and each text.

A toll-free number works too, after [its own review](https://help.twilio.com/articles/13264118705051). That review's checklist asks for an EIN. Short codes are for mass mailings, and approval takes [8 to 12 weeks](https://www.twilio.com/en-us/messaging/channels/sms/short-codes).

You need one account and one number for the whole site. Every text names the team it is for.

## What Twilio asks for

Three pages on your site answer most of the application. They are open to anyone, signed in or not, while texting is set to **Sign-ups only** or **On**. Copy their addresses from **Addresses Twilio asks for**:

- **Opt-in page** shows the sign-up form, the texts a member gets, and how to stop.
- **Terms of Service** says what the texts are and what they cost.
- **Privacy Policy** says what is kept and who handles it.

Members sign up behind a sign-in, so say that in the application and point to the opt-in page, which shows the same form. Twilio's [guide to the application](https://help.twilio.com/articles/11847054539547) also asks for a description and sample messages. The opt-in page has two you can copy.

## Connect the account

| Setting | Where it is in Twilio |
|---|---|
| **Account SID** and **Auth token** | The account's main page |
| **API key SID** and **API key secret** | API keys. Create a standard key for ECTLogger. Twilio shows the secret once |
| **Phone number** | The number you bought. Signed-in people see it on their team record and the terms page. Guests don't |

ECTLogger sends with the API key, so you can cancel that key without changing the account's own password. The secret and the token are stored encrypted and never shown again. Leave either box empty to keep the one that is saved.

**Check with Twilio** asks Twilio whether the settings work and the number can send texts. It sends no text. It can't tell whether the number has been approved, which Twilio shows on the number's own page.

**Most texts a month** stops the bill from running away. When the count reaches it, no text goes out until the first of the next month (UTC). The last fifth is kept for deployments, so other texts, such as confirmation codes and the reply to an answer, stop sooner. The count is of texts ECTLogger sends. Twilio also [charges for each text it receives](https://www.twilio.com/docs/messaging/api/message-resource), and ECTLogger can't limit those.

A deployment is usually two segments a person, and one more to confirm each answer. In December 2026 a segment cost about 1.3 cents from a US local number, [phone company fees](https://www.twilio.com/en-us/sms/pricing/us) included, and that is the figure the cost estimate uses.

## Replies

Members answer a deployment by replying to the text, and stop texts by replying **STOP**. Twilio has to know where to send those.

1. In **Admin → Texting**, copy **Replies (A message comes in)**.
2. In Twilio, open the number's page. Under Messaging, set **A message comes in** to **Webhook**, paste the address, and choose **HTTP POST**.
3. If the number is in a Messaging Service, leave that service's incoming messages set to [Defer to sender's webhook](https://www.twilio.com/docs/messaging/services), which is how Twilio sets it up.
4. Click **Check with Twilio**. It says so if the address is missing or different.

The end of the address, after `#`, tells Twilio to [try again](https://www.twilio.com/docs/usage/webhooks/webhooks-connection-overrides) if your server is restarting when a reply comes in. Copy it too.

If you change the phone number, leave this address on the old one in Twilio for as long as you own it. People may still reply **STOP** to an old text, and ECTLogger ends their texts from the new number too.

ECTLogger checks Twilio's signature on each one with the **Auth token**, so replace the token here when you change it in Twilio.

## Choose the teams

Under **Teams that can use texts**, turn the switch on for each team that may use them. **Signed up** counts the members who have agreed and confirmed their number. Turning a team off keeps their sign-ups and texts nobody.

**Sent** counts the team's deployment texts this month, and **Limit** is the most it may send. The site's own limit still applies.

## What members agree to

Only the member can sign up, on their own record: see [Get texts from ECTLogger](/docs/operators/your-team-record/#get-texts-from-ectlogger). A team lead can't do it for them, and neither can you. **Okay to text** on a team's roster is a note between teammates and doesn't count.

ECTLogger keeps the words each member saw, when they agreed, and when they stopped. A sign-up ends when the member stops it, changes their number, or leaves the team.

A member who replies **STOP** is blocked by Twilio from every text your number sends, whatever team it is for. ECTLogger ends their sign-ups on every team at the same time. When they text **START** from the same phone, ECTLogger brings those sign-ups back for the teams they are still on that use texts, and texts them the names.

### Say more when someone stops

Twilio, not ECTLogger, answers a STOP, and its usual reply doesn't name ECTLogger or say that emails still come. With a local number you can write your own, using Twilio's [Advanced Opt-Out](https://www.twilio.com/docs/messaging/tutorials/advanced-opt-out):

1. In Twilio, put the number in a Messaging Service. See step 3 of [Replies](#replies).
2. On the service's opt-out page, turn on Advanced Opt-Out. Twilio says only its support can turn it off again.
3. Set the reply to an opt-out to: *You won't get any more texts from ECTLogger, for any team. Emails still come. Reply START to get texts again.*

A US toll-free number always sends its own reply to STOP, so yours won't show.

## On a test server

A server with `EMAIL_ENABLED=false` sends no texts either. A copy of the database on a server with a different `SECRET_KEY` can't read the Twilio secrets, so it can't text anyone.

Changes to the settings, and turning a team on or off, are in the [activity log](/docs/admins/activity-log/). The secrets never are.
