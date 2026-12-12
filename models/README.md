# Detection model (optional)

Put a litter-detection model here to turn on AI detection in Clean Camp:

- `litter.onnx`: a YOLOv8-style model **trained on litter**, exported at 640 px
- `litter.labels.txt`: one class name per line, in the model's class order

Then run `python -m pip install -r requirements-model.txt` and restart the app.
The Clean Camp page says whether AI detection is on. See the main README for details.
Without a model the app still works: you mark litter yourself by tapping the photos.
