// n8n Code node "Sample incident email" (mode: Run Once for All Items).
// For testing without a mailbox: produces one email in the same shape as the
// Email Trigger (IMAP, format Simple). Synthetic: the policy IG/OFF/2025-26/0001
// is in the seed data and the loss date is inside its period.
return [
  {
    json: {
      subject: 'Incident report: fire at Suvarnarekha terminal, policy IG/OFF/2025-26/0001',
      from: 'Terminal Manager <terminal.manager@example.com>',
      date: 'Wed, 11 Mar 2026 09:15:00 +0530',
      textPlain: [
        'Dear Risk Team,',
        '',
        'A fire broke out in the pump house at the Suvarnarekha onshore receiving terminal, Gujarat coast, at about 02:30 on 10 March 2026. '
          + 'It started in a motor control panel, probably from an electrical short circuit. '
          + 'The terminal fire team put it out by 05:00. No one was hurt.',
        '',
        'Two crude transfer pumps, the control panel and cabling in the pump house were damaged. '
          + 'Our first estimate of the loss is INR 6.5 crore.',
        '',
        'Photos and the fire brigade report will follow.',
        '',
        'Regards,',
        'Terminal Manager (synthetic)',
      ].join('\n'),
      metadata: { 'message-id': '<sample-incident-0001@insureguard.example>' },
    },
  },
];
