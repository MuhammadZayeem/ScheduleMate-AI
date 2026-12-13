import pandas as pd
import joblib

from sklearn.model_selection import train_test_split

from sklearn.compose import ColumnTransformer

from sklearn.preprocessing import (
    OneHotEncoder,
    StandardScaler,
    LabelEncoder
)

from sklearn.pipeline import Pipeline

from sklearn.tree import DecisionTreeClassifier

from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)


# ==========================================
# STEP 1: LOAD CLEANED DATASET
# ==========================================

df = pd.read_csv("cleaned_data.csv")

print("DATASET LOADED SUCCESSFULLY")

print(df.head())


# ==========================================
# STEP 2: SEPARATE FEATURES AND TARGET
# ==========================================

X = df[["days_left", "duration", "category"]]

y = df["priority"]


print("\nINPUT FEATURES:")
print(X.head())

print("\nTARGET VARIABLE:")
print(y.head())


# ==========================================
# STEP 3: ENCODE TARGET LABELS
# ==========================================

label_encoder = LabelEncoder()

y = label_encoder.fit_transform(y)

print("\nENCODED PRIORITY LABELS:")
print(y)


# ==========================================
# STEP 4: SPLIT DATASET
# ==========================================

X_train, X_test, y_train, y_test = train_test_split(

    X,
    y,

    test_size=0.25,

    random_state=42,

    stratify=y

)

print("\nTRAINING DATA:", len(X_train))

print("TESTING DATA:", len(X_test))


# ==========================================
# STEP 5: PREPROCESSING
# ==========================================

preprocessor = ColumnTransformer(

    transformers=[

        (
            "numeric",
            StandardScaler(),
            ["days_left", "duration"]
        ),

        (
            "categorical",
            OneHotEncoder(handle_unknown="ignore"),
            ["category"]
        )

    ]

)


# ==========================================
# STEP 6: CREATE CLASSIFICATION MODEL
# ==========================================

model = Pipeline([

    ("preprocessing", preprocessor),

    (
        "classifier",
        DecisionTreeClassifier(
            max_depth=3,
            random_state=42
        )
    )

])


# ==========================================
# STEP 7: TRAIN MODEL
# ==========================================

model.fit(X_train, y_train)

print("\nMODEL TRAINING COMPLETED!")


# ==========================================
# STEP 8: MAKE PREDICTIONS
# ==========================================

predictions = model.predict(X_test)


# ==========================================
# STEP 9: MODEL EVALUATION
# ==========================================

accuracy = accuracy_score(
    y_test,
    predictions
)

print("\nMODEL ACCURACY:")

print(accuracy * 100, "%")


print("\nCLASSIFICATION REPORT:")

print(

    classification_report(

        y_test,

        predictions,

        labels=[0, 1, 2],

        target_names=label_encoder.classes_,

        zero_division=0

    )

)


print("\nCONFUSION MATRIX:")

print(

    confusion_matrix(
        y_test,
        predictions
    )

)


# ==========================================
# STEP 10: SAVE TRAINED MODEL
# ==========================================

joblib.dump(

    {
        "model": model,
        "label_encoder": label_encoder
    },

    "priority_model.pkl"

)

print("\nTRAINED MODEL SAVED SUCCESSFULLY!")
