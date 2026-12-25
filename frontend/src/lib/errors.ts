import type { ValidationErrorResponse } from "../types/api";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly validation: ValidationErrorResponse | null,
  ) {
    super(`HTTP ${status}`);
  }
}

/** Жария демода модель жоқ: пайдаланушыға себебі мен шешімі айтылады. */
export class DemoLimit extends ApiError {
  constructor(message: string) {
    super(503, null);
    this.message = message;
  }
}
