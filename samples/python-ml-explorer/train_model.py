"""Train and evaluate a small classifier on scikit-learn's bundled Iris data."""
from sklearn.datasets import load_iris
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline


def load_data():
    """Return feature matrix, labels, and human-readable class names."""
    dataset = load_iris()
    return dataset.data, dataset.target, dataset.target_names


def train_and_evaluate(test_size=0.25, random_state=17):
    """Split, fit, and evaluate a scaled logistic regression pipeline."""
    features, labels, class_names = load_data()
    x_train, x_test, y_train, y_test = train_test_split(
        features, labels, test_size=test_size, random_state=random_state,
        stratify=labels
    )
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=300))
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    return {
        "model": model,
        "accuracy": accuracy_score(y_test, predictions),
        "report": classification_report(y_test, predictions, target_names=class_names),
    }


if __name__ == "__main__":
    results = train_and_evaluate()
    print(f"Test accuracy: {results['accuracy']:.3f}")
    print(results["report"])
