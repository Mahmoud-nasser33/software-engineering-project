-- Fixed reference data: the four board templates of FR-05.
INSERT INTO board_templates (template_id, name, default_stages) VALUES
  (1, 'Basic',        '["To Do", "In Progress", "Done"]'),
  (2, 'Scrum Sprint', '["Backlog", "Sprint To Do", "In Progress", "Review", "Done"]'),
  (3, 'Bug Tracking', '["Reported", "Confirmed", "Fixing", "Testing", "Closed"]'),
  (4, 'Blank',        '[]');
