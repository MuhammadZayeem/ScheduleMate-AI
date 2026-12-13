import joblib
import pandas as pd

# ==========================================
# LOAD TRAINED MACHINE LEARNING MODEL
# ==========================================

saved_data = joblib.load("priority_model.pkl")

model = saved_data["model"]

label_encoder = saved_data["label_encoder"]


# ==========================================
# PREDICT TASK PRIORITY
# ==========================================

def predict_priority(days_left, duration, category):

    # Prepare input data
    task_data = pd.DataFrame([{

        "days_left": days_left,

        "duration": duration,

        "category": category

    }])

    # Predict encoded priority
    prediction = model.predict(task_data)

    # Convert encoded prediction into original label
    predicted_priority = label_encoder.inverse_transform(
        prediction
    )

    return predicted_priority[0]