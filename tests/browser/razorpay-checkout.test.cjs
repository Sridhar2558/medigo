const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const code = fs.readFileSync(path.join(__dirname, '../../static/js/razorpay-checkout.js'), 'utf8');

let click, options, failed, submissions = 0;
const logs = [];
const feedback = {};
const button = {
  disabled: false, dataset: { key: 'rzp_test_fixture', order: 'order_fixture', amount: '49900', plan: 'Basic' },
  addEventListener: (event, cb) => { click = cb; }
};
const form = {
  elements: Object.fromEntries(['razorpay_payment_id', 'razorpay_order_id', 'razorpay_signature'].map(k => [k, {}])),
  submit: () => submissions++
};
const ids = { 'pay-button': button, 'razorpay-confirmation': form, 'payment-feedback': feedback };
class FakeCheckout {
  constructor(opts) { options = opts; }
  on(event, cb) { assert.equal(event, 'payment.failed'); failed = cb; }
  open() {}
}
vm.runInNewContext(code, {
  document: { getElementById: id => ids[id] },
  window: { Razorpay: FakeCheckout },
  console: { warn: (...args) => logs.push(args.join(' ')) }
});
click();
assert.equal(button.disabled, true);
failed({ error: { code: 'BAD_REQUEST_ERROR', reason: 'payment_failed', description: 'private_data', metadata: { secret: 'private_data' } } });
assert.match(feedback.textContent, /code=BAD_REQUEST_ERROR/);
assert.match(feedback.textContent, /reason=payment_failed/);
assert.doesNotMatch(feedback.textContent, /private_data/);
assert.doesNotMatch(logs.join(), /private_data/);
const diagnostic = feedback.textContent;
options.modal.ondismiss();
assert.equal(feedback.textContent, diagnostic);
assert.equal(button.disabled, false);
assert.equal(submissions, 0);
click();
failed({error: {description: 'private_data'}});
assert.match(feedback.textContent, /No gateway error code received/);
options.modal.ondismiss();
click();
options.handler({razorpay_payment_id: 'pay_fixture', razorpay_order_id: 'order_fixture', razorpay_signature: 'test_signature'});
options.handler({razorpay_payment_id: 'pay_fixture', razorpay_order_id: 'order_fixture', razorpay_signature: 'test_signature'});
assert.equal(submissions, 1);
assert.equal(form.elements.razorpay_order_id.value, 'order_fixture');
assert.equal(button.disabled, true);
console.log('Razorpay checkout JavaScript regression checks passed.');
