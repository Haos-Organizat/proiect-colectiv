-- KAN-60 (#42) Scanarea biletelor la intrare.
--
-- 1. Păstrăm momentul exact al scanării, ca o a doua scanare să poată afișa ora la care
--    biletul a fost deja folosit.
ALTER TABLE tickets
    ADD COLUMN IF NOT EXISTS scanned_at TIMESTAMP WITH TIME ZONE;

-- 2. Validare atomică într-o singură tranzacție: rândul biletului este blocat cu FOR UPDATE,
--    așa că două dispozitive care scanează același bilet în același timp nu îl pot valida
--    amândouă; al doilea așteaptă commit-ul primului și primește 'deja_folosit' cu ora scanării.
CREATE OR REPLACE FUNCTION scaneaza_bilet(
    p_event_id INTEGER,
    p_code VARCHAR
)
RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_code TEXT;
    v_event_status TEXT;
    v_bilet tickets%ROWTYPE;
    v_holder_name TEXT;
    v_checked_in INTEGER;
    v_total_registered INTEGER;
BEGIN
    SELECT status INTO v_event_status
      FROM events
     WHERE id = p_event_id;

    IF LOWER(COALESCE(v_event_status, '')) IN ('anulat', 'cancelled') THEN
        SELECT
            COUNT(*) FILTER (WHERE LOWER(status) IN ('folosita', 'utilizata')),
            COUNT(*) FILTER (WHERE LOWER(status) IN ('activa', 'folosita', 'utilizata'))
          INTO v_checked_in, v_total_registered
          FROM tickets
         WHERE event_id = p_event_id;

        RETURN jsonb_build_object(
            'rezultat', 'eveniment_anulat',
            'checked_in', COALESCE(v_checked_in, 0),
            'total_registered', COALESCE(v_total_registered, 0)
        );
    END IF;

    v_code := UPPER(TRIM(COALESCE(p_code, '')));

    IF v_code = '' THEN
        SELECT
            COUNT(*) FILTER (WHERE LOWER(status) IN ('folosita', 'utilizata')),
            COUNT(*) FILTER (WHERE LOWER(status) IN ('activa', 'folosita', 'utilizata'))
          INTO v_checked_in, v_total_registered
          FROM tickets
         WHERE event_id = p_event_id;

        RETURN jsonb_build_object(
            'rezultat', 'invalid',
            'checked_in', COALESCE(v_checked_in, 0),
            'total_registered', COALESCE(v_total_registered, 0)
        );
    END IF;

    SELECT * INTO v_bilet
      FROM tickets
     WHERE UPPER(code) = v_code
       FOR UPDATE;

    IF NOT FOUND THEN
        SELECT
            COUNT(*) FILTER (WHERE LOWER(status) IN ('folosita', 'utilizata')),
            COUNT(*) FILTER (WHERE LOWER(status) IN ('activa', 'folosita', 'utilizata'))
          INTO v_checked_in, v_total_registered
          FROM tickets
         WHERE event_id = p_event_id;

        RETURN jsonb_build_object(
            'rezultat', 'invalid',
            'checked_in', COALESCE(v_checked_in, 0),
            'total_registered', COALESCE(v_total_registered, 0)
        );
    END IF;

    IF v_bilet.event_id <> p_event_id THEN
        SELECT
            COUNT(*) FILTER (WHERE LOWER(status) IN ('folosita', 'utilizata')),
            COUNT(*) FILTER (WHERE LOWER(status) IN ('activa', 'folosita', 'utilizata'))
          INTO v_checked_in, v_total_registered
          FROM tickets
         WHERE event_id = p_event_id;

        RETURN jsonb_build_object(
            'rezultat', 'alt_eveniment',
            'code', v_bilet.code,
            'checked_in', COALESCE(v_checked_in, 0),
            'total_registered', COALESCE(v_total_registered, 0)
        );
    END IF;

    SELECT TRIM(COALESCE(first_name, '') || ' ' || COALESCE(last_name, ''))
      INTO v_holder_name
      FROM users
     WHERE id = v_bilet.user_id;

    IF LOWER(v_bilet.status) IN ('folosita', 'utilizata') THEN
        SELECT
            COUNT(*) FILTER (WHERE LOWER(status) IN ('folosita', 'utilizata')),
            COUNT(*) FILTER (WHERE LOWER(status) IN ('activa', 'folosita', 'utilizata'))
          INTO v_checked_in, v_total_registered
          FROM tickets
         WHERE event_id = p_event_id;

        RETURN jsonb_build_object(
            'rezultat', 'deja_folosit',
            'ticket_id', v_bilet.id,
            'code', v_bilet.code,
            'holder_name', COALESCE(v_holder_name, ''),
            'scanned_at', v_bilet.scanned_at,
            'checked_in', COALESCE(v_checked_in, 0),
            'total_registered', COALESCE(v_total_registered, 0)
        );
    END IF;

    IF LOWER(v_bilet.status) <> 'activa' THEN
        SELECT
            COUNT(*) FILTER (WHERE LOWER(status) IN ('folosita', 'utilizata')),
            COUNT(*) FILTER (WHERE LOWER(status) IN ('activa', 'folosita', 'utilizata'))
          INTO v_checked_in, v_total_registered
          FROM tickets
         WHERE event_id = p_event_id;

        RETURN jsonb_build_object(
            'rezultat', 'anulat',
            'ticket_id', v_bilet.id,
            'code', v_bilet.code,
            'holder_name', COALESCE(v_holder_name, ''),
            'checked_in', COALESCE(v_checked_in, 0),
            'total_registered', COALESCE(v_total_registered, 0)
        );
    END IF;

    UPDATE tickets
       SET status = 'folosita',
           scanned_at = NOW()
     WHERE id = v_bilet.id
    RETURNING * INTO v_bilet;

    SELECT
        COUNT(*) FILTER (WHERE LOWER(status) IN ('folosita', 'utilizata')),
        COUNT(*) FILTER (WHERE LOWER(status) IN ('activa', 'folosita', 'utilizata'))
      INTO v_checked_in, v_total_registered
      FROM tickets
     WHERE event_id = p_event_id;

    RETURN jsonb_build_object(
        'rezultat', 'valid',
        'ticket_id', v_bilet.id,
        'code', v_bilet.code,
        'holder_name', COALESCE(v_holder_name, ''),
        'scanned_at', v_bilet.scanned_at,
        'checked_in', COALESCE(v_checked_in, 0),
        'total_registered', COALESCE(v_total_registered, 0)
    );
END;
$$;

REVOKE EXECUTE ON FUNCTION scaneaza_bilet(INTEGER, VARCHAR) FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE EXECUTE ON FUNCTION scaneaza_bilet(INTEGER, VARCHAR)
            FROM anon, authenticated;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        GRANT EXECUTE ON FUNCTION scaneaza_bilet(INTEGER, VARCHAR) TO service_role;
    END IF;
END;
$$;
