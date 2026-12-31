(() => {
  'use strict';
  const button = document.getElementById('pay-button');
  const form = document.getElementById('razorpay-confirmation');
  const feedback = document.getElementById('payment-feedback');
  if (!button || !form || !feedback) return;
  const tell = (message) => { feedback.textContent = message; };
  let processing = false;
  button.addEventListener('click', () => {
    if (processing) return;
    if (!window.Razorpay) {
      tell('Razorpay Checkout could not load. Check your connection and try again.');
      return;
    }
    button.disabled = true;
    processing = true;
    let submitted = false;
    let lastFailure = '';
    // Only show non-sensitive categorical fields, never the raw gateway response.
    const diagnostic = (response) => {
      const error = response && response.error;
      const fields = ['code', 'source', 'step', 'reason'];
      return fields.flatMap((field) => {
        const value = error && error[field];
        return typeof value === 'string' && /^[a-zA-Z0-9_-]{1,100}$/.test(value)
          ? [field + '=' + value] : [];
      }).join(' | ') || 'No gateway error code received';
    };
    const unlock = () => { if (!submitted) { button.disabled = false; processing = false; } };
    try {
      const checkout = new window.Razorpay({
        key: button.dataset.key,
        order_id: button.dataset.order,
        amount: Number(button.dataset.amount),
        currency: 'INR',
        name: 'Medigo',
        description: button.dataset.plan + ' pharmacy subscription',
        theme: { color: '#087d68' },
        handler: (response) => {
          if (submitted) return;
          if (!response.razorpay_payment_id || !response.razorpay_order_id || !response.razorpay_signature) {
            tell('Checkout returned an incomplete response. Check payment status before retrying.');
            unlock();
            return;
          }
          submitted = true;
          tell('Verifying payment securely. Please wait…');
          for (const field of ['razorpay_payment_id', 'razorpay_order_id', 'razorpay_signature']) {
            form.elements[field].value = response[field];
          }
          form.submit();
        },
        modal: { ondismiss: () => {
          if (!submitted) {
            tell(lastFailure || 'Checkout closed. No payment has been confirmed. Check payment status before retrying.');
            unlock();
          }
        }}
      });
      checkout.on('payment.failed', (response) => {
        if (submitted) return;
        const details = diagnostic(response);
        lastFailure = 'Payment attempt failed: ' + details + '. Check payment status before retrying.';
        tell(lastFailure);
        console.warn('[Medigo] Razorpay payment failed:', details);
      });
      checkout.open();
    } catch (error) {
      tell('Checkout could not open. No subscription has been activated.');
      unlock();
    }
  });
})();
