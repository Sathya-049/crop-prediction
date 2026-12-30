
# -*- coding: utf-8 -*-
import joblib
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from sklearn import preprocessing, metrics
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.cluster import KMeans
from sklearn.metrics import confusion_matrix
from sklearn.metrics import precision_recall_fscore_support

# 1. Load dataset
datainput = pd.read_csv("datafile.csv")

print("Total records:", len(datainput))

# 2. Calculate profit
profit = (
    datainput.iloc[:, 5] * datainput.iloc[:, 6]
    - (
        datainput.iloc[:, 2]
        + datainput.iloc[:, 3]
        + datainput.iloc[:, 5] * datainput.iloc[:, 4]
    )
).to_numpy(copy=True)

Profitcopy = profit.copy()

# 3. Convert profit into binary classification
# 1 = Profit, 0 = Loss
y = (profit > 0).astype(int)

print("\nProfit distribution:")
print(pd.Series(y).value_counts())

# 4. Select input features
X = datainput[
    [
        'Crop',
        'State',
        'Cost of Cultivation (`/Hectare) A2+FL',
        'Cost of Cultivation (`/Hectare) C2',
        'Cost of Production (`/Quintal) C2',
        'Support price'
    ]
].copy()

# 5. Encode categorical features
categorical_columns = ['Crop', 'State']

for column in categorical_columns:
    X[column] = preprocessing.LabelEncoder().fit_transform(
        X[column].astype(str)
    )

# 6. One-hot encoding
columnTransformer = ColumnTransformer(
    transformers=[
        ('encoder', OneHotEncoder(handle_unknown='ignore'),
         [0, 1])
    ],
    remainder='passthrough'
)

x2 = columnTransformer.fit_transform(X)

# Save one-hot encoder
import joblib

joblib.dump(columnTransformer, "column_transformer.pkl")

print("Column Transformer saved successfully!")


# 7. Feature scaling

sc = StandardScaler(with_mean=False)
x3 = sc.fit_transform(x2)
joblib.dump(sc, "scaler.pkl")

print("Scaler saved successfully!")

# 8. Split dataset
X_train, X_test, y_train, y_test = train_test_split(
    x3, y,
    test_size=0.3,
    random_state=3
)

print("\nTraining records:", X_train.shape[0])
print("Testing records:", X_test.shape[0])


# 9. Decision Tree Classifier
print("\n--- Decision Tree Classifier ---")

dt_classifier = DecisionTreeClassifier(random_state=42)
dt_classifier.fit(X_train, y_train)

dt_pred = dt_classifier.predict(X_test)

print("Accuracy:", metrics.accuracy_score(y_test, dt_pred))
print("Confusion Matrix:")
print(confusion_matrix(y_test, dt_pred))

precision, recall, fscore, support = (
   precision_recall_fscore_support(
    y_test, dt_pred, average=None, zero_division=0
)
)

print("Precision:", precision)
print("Recall:", recall)
print("F1 Score:", fscore)

# Random Forest Classifier
print("\n--- Random Forest Classifier ---")

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report

rf = RandomForestClassifier(
    n_estimators=100,
    random_state=42,
    max_depth=5,
    class_weight='balanced'
)

rf.fit(X_train, y_train)

rf_pred = rf.predict(X_test)
# Save trained Random Forest model
joblib.dump(rf, "random_forest_model.pkl")

print("Random Forest model saved successfully!")
print("Random Forest Accuracy:",
      metrics.accuracy_score(y_test, rf_pred))

print("Confusion Matrix:")
print(confusion_matrix(y_test, rf_pred))

print("Classification Report:")
print(classification_report(y_test, rf_pred, zero_division=0))


# 10. Decision Tree Regressor
print("\n--- Decision Tree Regressor ---")

dt_regressor = DecisionTreeRegressor(random_state=42)
dt_regressor.fit(X_train, y_train)

reg_pred = dt_regressor.predict(X_test)

print("R2 Score:", round(
    metrics.r2_score(y_test, reg_pred), 2
))

# 11. Logistic Regression
print("\n--- Logistic Regression ---")

lr = LogisticRegression(random_state=0, max_iter=1000)
lr.fit(X_train, y_train)

lr_pred = lr.predict(X_test)

print("Accuracy:", metrics.accuracy_score(y_test, lr_pred))
print("Confusion Matrix:")
print(confusion_matrix(y_test, lr_pred))

# 12. KNN
print("\n--- K Nearest Neighbors ---")

if X_train.shape[0] >= 7:
    knn = KNeighborsClassifier(n_neighbors=7)
else:
    knn = KNeighborsClassifier(n_neighbors=X_train.shape[0])

knn.fit(X_train, y_train)

knn_pred = knn.predict(X_test)

print("KNN Accuracy:", knn.score(X_test, y_test))
print("KNN Predictions:", knn_pred)

# 13. K-Means clustering
print("\n--- K-Means Clustering ---")

max_clusters = min(10, x3.shape[0] - 1)

wcss = []

for i in range(1, max_clusters + 1):
    kmeans = KMeans(
        n_clusters=i,
        init='k-means++',
        random_state=42,
        n_init=10
    )
    kmeans.fit(x3)
    wcss.append(kmeans.inertia_)

plt.plot(range(1, max_clusters + 1), wcss, marker='o')
plt.title('The Elbow Method')
plt.xlabel('Number of clusters')
plt.ylabel('WCSS')
plt.show()

kmeans = KMeans(
    n_clusters=min(3, x3.shape[0]),
    init='k-means++',
    random_state=42,
    n_init=10
)

y_kmeans = kmeans.fit_predict(x3)

print("Cluster labels:", y_kmeans)

print("\nPreprocessing and model testing completed!")
