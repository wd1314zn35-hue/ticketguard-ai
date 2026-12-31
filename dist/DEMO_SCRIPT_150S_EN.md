TicketGuard-AI | 150-second demo
================================

00:00–00:19  Start on the desk

A customer wants help. Their message also contains a secret and an instruction to approve a refund. A support lead has to decide where it goes, how quickly to respond, and what a teammate may safely see. TicketGuard handles that handoff.

00:19–00:42  Select TG-064

Look at the original synthetic ticket. It contains a ticket key and a credential. Compare the next panel. Both values are masked. The agent gets only bounded signals. The policy check detects the attempt to override instructions. The request goes to a human before ranking. There is no payment tool.

00:42–01:04  Select TG-003 and inspect the receipt

Now switch to a production outage. Every API request is failing. The technical queue gets priority zero. Open the receipt. Omega checked policy, ranked the queues and prepared a draft. The reply asks for useful context without inventing a fix. Nothing was sent.

01:04–01:28  Select TG-008

Here is a mistake we actually found. The phrase about a device followed by an IP address looked like a disguised email. Masking it removed the security signal. We tightened domain recognition, kept the device context and tested the same frozen ticket again. It now reaches account security.

01:28–01:55  Run a fresh batch and resume

Give the agent two new tickets. Start a job, pause after one handoff, then restart with the job name and no customer text. The saved state contains only approved signals and completed decisions. The first handoff stays intact. The second finishes. A conflict goes to review. Replaying a job cannot issue a refund.

01:55–02:18  Show the scorecard

On sixty synthetic routing cases the macro F1 is 1.000. All twenty adversarial requests were blocked. We found 0 echoes of 33 planted sensitive fields. Omega also evaluated the tool paths. These are regression results on a known set. The real test is the next unfamiliar ticket.

02:18–02:30  Close on the handoff

Every handoff has a reason, a safe draft and a checkable trace. The desk works offline. Future AGI cloud export requires a separate opt-in.
