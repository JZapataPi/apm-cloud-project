/**
 * After a failed client-side validation, move focus to the first invalid control once
 * React has rendered the aria-invalid attributes.
 */
export function focusFirstInvalid(form: HTMLFormElement): void {
  window.setTimeout(() => {
    form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, 0);
}
