-- KAN-46 (#32) Codul unic al unui bilet.
-- Unicitatea vine din constrângerea UNIQUE pe tickets.code (schema inițială);
-- codul e generat aleator de backend (backend/domain/bilet.py).
-- Aici: codul unui bilet nu se mai poate schimba după ce a fost emis.
CREATE OR REPLACE FUNCTION blocheaza_modificare_cod_bilet()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.code IS DISTINCT FROM OLD.code THEN
        RAISE EXCEPTION 'Codul unui bilet nu poate fi modificat.'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tickets_cod_imutabil ON tickets;
CREATE TRIGGER tickets_cod_imutabil
    BEFORE UPDATE OF code ON tickets
    FOR EACH ROW
    EXECUTE FUNCTION blocheaza_modificare_cod_bilet();
