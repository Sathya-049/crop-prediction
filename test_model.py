
import joblib
import os

model_path = "random_forest_model.pkl"

if os.path.exists(model_path):
    model = joblib.load(model_path)
    print("Random Forest model loaded successfully!")

    print("\nModel information:")
    print(model)

else:
    print("Model file not found!")
