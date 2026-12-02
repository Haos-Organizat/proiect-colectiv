-- KAN-49 (#35) Renunțare la înscriere.
--
-- Biletul nu se șterge: devine 'anulata', ca să rămână în istoric și ca statisticile
-- organizatorului (#45) să nu-l mai numere. Locul se eliberează singur, pentru că
-- inscrie_la_eveniment numără doar biletele 'activa'. Scanarea la intrare trebuie să
-- accepte tot doar biletele 'activa', deci un bilet anulat devine invalid.

ALTER TABLE tickets
    ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMP WITH TIME ZONE;

-- Totul într-o singură tranzacție: rândul biletului este blocat (FOR UPDATE), așa că
-- renunțarea nu se poate suprapune cu o scanare la intrare a aceluiași bilet.
CREATE OR REPLACE FUNCTION renunta_la_inscriere(
    p_user_id INTEGER,
    p_ticket_id INTEGER
)
RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_bilet tickets%ROWTYPE;
    v_event events%ROWTYPE;
BEGIN
    SELECT * INTO v_bilet FROM tickets WHERE id = p_ticket_id FOR UPDATE;
    -- Biletul altcuiva arată ca unul inexistent: nu dezvăluim că există.
    IF NOT FOUND OR v_bilet.user_id <> p_user_id THEN
        RETURN jsonb_build_object('rezultat', 'negasit');
    END IF;
    IF v_bilet.status IN ('folosita', 'utilizata') THEN
        RETURN jsonb_build_object('rezultat', 'folosit');
    END IF;
    IF v_bilet.status <> 'activa' THEN
        RETURN jsonb_build_object('rezultat', 'deja_anulat');
    END IF;

    SELECT * INTO v_event FROM events WHERE id = v_bilet.event_id;
    IF v_event.status = 'anulat' THEN
        RETURN jsonb_build_object('rezultat', 'eveniment_anulat');
    END IF;
    IF v_event.start_time <= NOW() THEN
        RETURN jsonb_build_object('rezultat', 'trecut');
    END IF;

    UPDATE tickets
       SET status = 'anulata', cancelled_at = NOW()
     WHERE id = p_ticket_id
    RETURNING * INTO v_bilet;

    RETURN jsonb_build_object('rezultat', 'anulat', 'bilet', to_jsonb(v_bilet));
END;
$$;

REVOKE EXECUTE ON FUNCTION renunta_la_inscriere(INTEGER, INTEGER) FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE EXECUTE ON FUNCTION renunta_la_inscriere(INTEGER, INTEGER)
            FROM anon, authenticated;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        GRANT EXECUTE ON FUNCTION renunta_la_inscriere(INTEGER, INTEGER) TO service_role;
    END IF;
END;
$$;
