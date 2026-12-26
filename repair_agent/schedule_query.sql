-- Tomorrow's schedule by technician. 'held' rows wait for a human: do not send the technician yet.
SELECT t.name AS technician, s.slot_id AS slot, s.state, v.id AS visit, c.name AS customer,
       v.appliance, v.problem, v.landmark
FROM schedule s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v      ON v.id = s.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE s.visit_date = %(visit_date)s
ORDER BY t.name, s.slot_id;
