-- KAN-71 (#53) Ciorne de evenimente: nimeni nu se poate înscrie la o ciornă,
-- regula e impusă și în baza de date (ca la #51).
CREATE OR REPLACE FUNCTION inscrie_la_eveniment(
    p_user_id INTEGER,
    p_event_id INTEGER,
    p_cod VARCHAR
)
RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_event events%ROWTYPE;
    v_ocupate INTEGER;
    v_bilet tickets%ROWTYPE;
    v_constrangere TEXT;
BEGIN
    SELECT * INTO v_event FROM events WHERE id = p_event_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('rezultat', 'negasit');
    END IF;
    IF v_event.organizer_id = p_user_id THEN
        RETURN jsonb_build_object('rezultat', 'este_organizator');
    END IF;
    IF v_event.status IN ('ciorna', 'draft') THEN
        RETURN jsonb_build_object('rezultat', 'ciorna');
    END IF;
    IF v_event.status = 'anulat' THEN
        RETURN jsonb_build_object('rezultat', 'anulat');
    END IF;
    IF v_event.start_time <= NOW() THEN
        RETURN jsonb_build_object('rezultat', 'trecut');
    END IF;
    IF EXISTS (
        SELECT 1 FROM tickets WHERE event_id = p_event_id AND user_id = p_user_id
    ) THEN
        RETURN jsonb_build_object('rezultat', 'deja_inscris');
    END IF;

    SELECT COUNT(*) INTO v_ocupate
      FROM tickets
     WHERE event_id = p_event_id AND status = 'activa';
    IF v_ocupate >= COALESCE(v_event.capacity, 0) THEN
        RETURN jsonb_build_object('rezultat', 'locuri_epuizate');
    END IF;

    BEGIN
        INSERT INTO tickets (user_id, event_id, code, status)
        VALUES (p_user_id, p_event_id, p_cod, 'activa')
        RETURNING * INTO v_bilet;
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS v_constrangere = CONSTRAINT_NAME;
        IF v_constrangere = 'unique_user_event_ticket' THEN
            RETURN jsonb_build_object('rezultat', 'deja_inscris');
        END IF;
        RETURN jsonb_build_object('rezultat', 'cod_duplicat');
    END;

    RETURN jsonb_build_object('rezultat', 'inscris', 'bilet', to_jsonb(v_bilet));
END;
$$;

REVOKE EXECUTE ON FUNCTION inscrie_la_eveniment(INTEGER, INTEGER, VARCHAR) FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE EXECUTE ON FUNCTION inscrie_la_eveniment(INTEGER, INTEGER, VARCHAR)
            FROM anon, authenticated;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        GRANT EXECUTE ON FUNCTION inscrie_la_eveniment(INTEGER, INTEGER, VARCHAR)
            TO service_role;
    END IF;
END;
$$;
