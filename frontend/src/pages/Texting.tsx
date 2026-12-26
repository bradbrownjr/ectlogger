import { useEffect, useState, type ReactNode } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Box, CircularProgress, Container, Link, Paper, Stack, Typography } from '@mui/material';
import Sensitive from '../components/shared/Sensitive';
import { textingApi, type TextingPublic } from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import { showNumber, TEXTING_PAGES } from '../utils/textNumbers';
import TextsAgreement from '../components/teams/TextsAgreement';

// ========== PUBLIC PAGES ABOUT TEXTS ==========
// How people sign up, the terms and the privacy policy, open to anyone. Twilio reviews all three before it
// approves a number, and asks for separate addresses for the terms and the policy
// (help.twilio.com/articles/13264118705051, read 2026-12-25). Who runs the site and the help address come
// from Admin > Texting, so another site's pages name its own operator. "Message and data rates may apply",
// "Wireless carriers are not liable..." and the opt-in data sentence are Twilio's required words.

function TextingPage({ title, children }: { title: string; children: (about: TextingPublic) => ReactNode }) {
  const [about, setAbout] = useState<TextingPublic | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    textingApi.about().then(({ data }) => { if (active) setAbout(data); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load this page.')); });
    return () => { active = false; };
  }, []);
  return <Container maxWidth="md" sx={{ py: { xs: 2, sm: 4 } }}>
    <Paper sx={{ p: { xs: 2, sm: 4 } }}>
      <Stack spacing={2}>
        <Typography variant="h4" component="h1">{title}</Typography>
        {error && <Alert severity="error">{error}</Alert>}
        {!about && !error && <CircularProgress aria-label="Loading" />}
        {about && !about.open && <Typography>This site doesn&apos;t send text messages.</Typography>}
        {about?.open && children(about)}
      </Stack>
    </Paper>
  </Container>;
}

const Heading = ({ children }: { children: ReactNode }) => <Typography variant="h6" component="h2" sx={{ pt: 1 }}>{children}</Typography>;
// The shared ContactLink adds an icon button, which is for a record, not the middle of a sentence.
const Help = ({ email }: { email: string | null }) => <Sensitive kind="email" value={email}>
  <Link href={`mailto:${email}`}>{email}</Link>
</Sensitive>;
const Sample = ({ children }: { children: ReactNode }) => <Box component="blockquote"
  sx={{ m: 0, p: 1.5, borderLeft: 4, borderColor: 'primary.main', bgcolor: 'action.hover', overflowWrap: 'anywhere' }}>{children}</Box>;

// ---------- How people sign up ----------
export function TextingSignUp() {
  return <TextingPage title="Text messages from ECTLogger">{(about) => <>
    <Typography>
      ECTLogger is run by {about.operator_name}. Volunteer emergency communications teams use it to keep their rosters and to ask
      members to help. A member can choose to get those requests by text.
    </Typography>
    <Heading>How members sign up</Heading>
    <Typography>
      A member signs in, opens their own record on the team&apos;s page and goes to Contact and sharing. They type their number, tick the
      box and select Sign up for texts. The box starts empty, and nobody else can tick it for them, their team&apos;s leaders included.
      Texts are optional: a member who says no keeps their place on the team and everything else in ECTLogger.
    </Typography>
    <Typography>This is the form, shown here so anyone can read it:</Typography>
    <Paper variant="outlined" sx={{ p: 2 }}>
      <TextsAgreement notice={about.notice_text ?? ''} number="(207) 555-0123" agreed={false} sample />
    </Paper>
    <Typography>Next, ECTLogger texts a code to the number. The member types it on the same page to show the phone is theirs:</Typography>
    <Sample>{about.code_sample}</Sample>
    <Typography>Then one text says the sign-up worked:</Typography>
    <Sample>{about.welcome_sample}</Sample>
    <Heading>What the team sends</Heading>
    <Typography>When a team opens or changes a deployment, its leaders can text the members on it who signed up:</Typography>
    <Sample>{about.deployment_sample}</Sample>
    <Typography>When a member answers, ECTLogger texts back that the answer was recorded.</Typography>
    <Heading>Stopping</Heading>
    <Typography>
      Reply <strong>STOP</strong> to any text to end texts from every team on ECTLogger, or select Stop texts on your record to end one
      team&apos;s. If you change your mind after replying STOP, reply <strong>START</strong> and those texts begin again. Reply <strong>HELP</strong> for help, or write to <Help email={about.support_email} />.
    </Typography>
    <Typography><Link component={RouterLink} to={TEXTING_PAGES.terms}>Terms of Service</Link> · <Link component={RouterLink} to={TEXTING_PAGES.privacy}>Privacy Policy</Link></Typography>
  </>}</TextingPage>;
}

// ---------- Terms ----------
export function TextingTerms() {
  return <TextingPage title="Terms of Service for text messages">{(about) => <>
    <Typography>These terms cover the ECTLogger text message program, run by {about.operator_name}.</Typography>
    <Heading>What you get</Heading>
    <Typography>
      Recurring texts from the volunteer teams you sign up for, about deployments, exercises and drills, and a one-time code to confirm
      your number. Each text names ECTLogger, and the team it is from. ECTLogger sends no advertising.
    </Typography>
    <Heading>How often, and what it costs</Heading>
    <Typography>
      Message frequency varies with what your team is doing. <strong>Message and data rates may apply.</strong> ECTLogger doesn&apos;t charge
      for texts.
    </Typography>
    <Heading>Stopping and getting help</Heading>
    <Typography>
      <strong>Reply STOP</strong> to any text to opt out. That ends texts from every team on ECTLogger. Reply
      <strong>START</strong> to get them again. <strong>Reply HELP for help</strong>, or
      write to <Help email={about.support_email} />.{about.from_number && <> Texts come from <Sensitive kind="phone" value={showNumber(about.from_number)} />.</>}
    </Typography>
    <Heading>Your phone</Heading>
    <Typography>Sign up only a phone that is yours, and change the number on your record if you get a new one.</Typography>
    <Heading>Delivery</Heading>
    <Typography>
      Wireless carriers are not liable for delayed or undelivered messages. A text can arrive late or not at all, so don&apos;t depend on
      one in an emergency. If you are in danger, call 911.
    </Typography>
    <Typography>The <Link component={RouterLink} to={TEXTING_PAGES.privacy}>Privacy Policy</Link> says what happens to your number.</Typography>
  </>}</TextingPage>;
}

// ---------- Privacy ----------
export function TextingPrivacy() {
  return <TextingPage title="Privacy Policy for text messages">{(about) => <>
    <Typography>This policy covers the ECTLogger text message program, run by {about.operator_name}.</Typography>
    <Heading>What is kept</Heading>
    <Typography component="ul" sx={{ pl: 3, m: 0 }}>
      <li>Your number, encrypted, and when you confirmed it.</li>
      <li>What you agreed to, in the words you saw, for which team, and when you agreed or stopped.</li>
      <li>That a text was sent, what kind, for which team, and whether it was delivered. The words of a code or sign-up text aren&apos;t kept.</li>
      <li>What you text back about a deployment. Your team&apos;s leaders can read a reply that isn&apos;t a plain answer.</li>
    </Typography>
    <Heading>What it is for</Heading>
    <Typography>
      Sending the texts you signed up for, and keeping a record that you agreed. Your number isn&apos;t shown to your team here. The
      number on your team&apos;s roster is separate, and your team sees that one.
    </Typography>
    <Heading>Who else handles it</Heading>
    <Typography>
      <Link href="https://www.twilio.com/en-us/legal/privacy" target="_blank" rel="noopener">Twilio</Link> and your phone company carry the
      texts, so they handle your number and the words of each text. All the above categories exclude text messaging originator opt-in data
      and consent; this information won&apos;t be shared with any third parties. We do not sell or share your SMS opt-in data or personal
      information with third parties for marketing purposes.
    </Typography>
    <Heading>How long</Heading>
    <Typography>
      Your number is kept until you change it or your account is deleted. The record of what you agreed to is kept after you stop, and is
      deleted with your account or with the team. The record of texts sent to you and what you texted back stays with the team&apos;s
      deployments, also after your account is deleted. Backups hold copies until they expire.
    </Typography>
    <Heading>Your choices</Heading>
    <Typography>
      You can stop, change your number, or download what is kept about you from your record on the team&apos;s page. For anything else,
      write to <Help email={about.support_email} />.
    </Typography>
    <Typography>See also the <Link component={RouterLink} to={TEXTING_PAGES.terms}>Terms of Service</Link>.</Typography>
  </>}</TextingPage>;
}
