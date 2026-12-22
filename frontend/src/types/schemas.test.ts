import { describe, expect, it } from 'vitest';
import { loginSchema, manualScanSchema, orderSchema, registerSchema } from './schemas';

const validRegister = {
  firstName: 'Ana',
  lastName: 'Popescu',
  email: 'ana@ubbcluj.ro',
  password: 'Parola123',
  confirmPassword: 'Parola123',
  isOrganizer: false,
  acceptTerms: true as const,
};

function errorFor(result: { success: boolean; error?: { issues: { path: PropertyKey[] }[] } }) {
  return result.error?.issues.map((i) => i.path.join('.')) ?? [];
}

describe('loginSchema', () => {
  it('accepts a valid email and password', () => {
    expect(loginSchema.safeParse({ email: 'ana@ubbcluj.ro', password: 'x' }).success).toBe(true);
  });

  it('rejects an empty or malformed email and an empty password', () => {
    expect(errorFor(loginSchema.safeParse({ email: '', password: 'x' }))).toContain('email');
    expect(errorFor(loginSchema.safeParse({ email: 'nu-e-email', password: 'x' }))).toContain(
      'email',
    );
    expect(errorFor(loginSchema.safeParse({ email: 'a@b.ro', password: '' }))).toContain(
      'password',
    );
  });
});

describe('registerSchema', () => {
  it('accepts valid data', () => {
    expect(registerSchema.safeParse(validRegister).success).toBe(true);
  });

  it.each([
    ['short password', { password: 'Ab1', confirmPassword: 'Ab1' }, 'password'],
    ['no uppercase', { password: 'parola1234', confirmPassword: 'parola1234' }, 'password'],
    ['no lowercase', { password: 'PAROLA1234', confirmPassword: 'PAROLA1234' }, 'password'],
    ['mismatched confirmation', { confirmPassword: 'Altceva123' }, 'confirmPassword'],
    ['empty first name', { firstName: '  ' }, 'firstName'],
    ['name over 30 characters', { lastName: 'x'.repeat(31) }, 'lastName'],
    ['terms not accepted', { acceptTerms: false }, 'acceptTerms'],
  ])('rejects %s', (_label, patch, field) => {
    const result = registerSchema.safeParse({ ...validRegister, ...patch });
    expect(errorFor(result)).toContain(field);
  });
});

describe('orderSchema', () => {
  it('limits the quantity by the per-order cap and by the seats left', () => {
    expect(orderSchema(5, 20).safeParse({ quantity: 5 }).success).toBe(true);
    expect(orderSchema(5, 20).safeParse({ quantity: 6 }).success).toBe(false);
    expect(orderSchema(5, 2).safeParse({ quantity: 3 }).success).toBe(false);
  });

  it('rejects zero and fractional quantities', () => {
    expect(orderSchema(5, 20).safeParse({ quantity: 0 }).success).toBe(false);
    expect(orderSchema(5, 20).safeParse({ quantity: 1.5 }).success).toBe(false);
  });
});

describe('manualScanSchema', () => {
  it('requires a non-empty code of at most 100 characters', () => {
    expect(manualScanSchema.safeParse({ code: 'UC-1234' }).success).toBe(true);
    expect(manualScanSchema.safeParse({ code: '   ' }).success).toBe(false);
    expect(manualScanSchema.safeParse({ code: 'x'.repeat(101) }).success).toBe(false);
  });
});
