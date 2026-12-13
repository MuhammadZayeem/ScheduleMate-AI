from ml_model import predict_priority

prediction = predict_priority(
    days_left=2,
    duration=5,
    category="Assignment"
)

print("Predicted Task Priority:", prediction)