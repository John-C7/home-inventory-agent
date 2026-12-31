# 067: Plan

1. **What's kept** (`products.py`, pure part): the address rules, `product` on an item, one list of cases for the computer, the web and the phone.
2. **Out and back**: `details` in a pack's words, the search words, and an answer read strictly. Yes is one commit.
3. **Web**: fields while adding (one thing, or many from photos), the product panel on a thing's page, the tick box and step 3 of a pack.
4. **Phone**: the same fields with a barcode scanner while adding, and a card on a thing's page, both through the outbox.

## Deviations
- **The search words weren't tried in the Gemini, ChatGPT or Claude apps.** The tests read answers in the forms such apps use. The first real one is the owner's.
- The barcode scanner was tested with a camera that's made up. Reading a barcode in a photo depends on the browser (`BarcodeDetector`: Chrome on Android and on a Mac), so
  elsewhere the button isn't there.
- The phone app doesn't make packs, as before.
