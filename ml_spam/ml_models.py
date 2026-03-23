# ml_spam/ml_models.py
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
import re
import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
import os
from django.conf import settings

# Download NLTK data
try:
    nltk.data.find('tokenizers/punkt')
except:
    nltk.download('punkt')
    nltk.download('stopwords')
    nltk.download('wordnet')

class SpamMLModel:
    """Machine Learning Model for Spam Detection"""
    
    def __init__(self):
        self.model = None
        self.vectorizer = None
        self.lemmatizer = WordNetLemmatizer()
        self.stop_words = set(stopwords.words('english'))
        self.is_trained = False
        self.training_accuracy = 0
        
        # Filipino stopwords for barangay context
        self.filipino_stopwords = {
            'po', 'opo', 'na', 'ng', 'sa', 'ang', 'ay', 'ko', 'mo', 'siya',
            'kami', 'tayo', 'sila', 'ito', 'iyan', 'doon', 'dito', 'kasi'
        }
        self.stop_words.update(self.filipino_stopwords)
        
        # Model paths
        self.model_path = os.path.join(settings.BASE_DIR, 'spam_model.pkl')
        self.vectorizer_path = os.path.join(settings.BASE_DIR, 'vectorizer.pkl')
        
        self.load_model()
    
    def clean_text(self, text):
        """Clean and preprocess text for ML"""
        if not text:
            return ""
        
        text = text.lower()
        text = re.sub(r'http\S+|www\S+|https\S+', '', text)
        text = re.sub(r'[^a-zA-Z\sñáéíóú]', ' ', text)
        text = ' '.join(text.split())
        
        words = nltk.word_tokenize(text)
        words = [self.lemmatizer.lemmatize(word) for word in words 
                if word not in self.stop_words and len(word) > 2]
        
        return ' '.join(words)
    
    def train_model(self, labeled_data):
        """Train ML model on labeled complaints"""
        if len(labeled_data) < 10:
            return False
        
        texts = [self.clean_text(item['text']) for item in labeled_data]
        labels = [item['is_spam'] for item in labeled_data]
        
        self.vectorizer = TfidfVectorizer(max_features=500, ngram_range=(1, 2))
        X = self.vectorizer.fit_transform(texts)
        y = np.array(labels)
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        self.model.fit(X_train, y_train)
        
        y_pred = self.model.predict(X_test)
        self.training_accuracy = accuracy_score(y_test, y_pred)
        self.is_trained = True
        
        self.save_model()
        
        return {'accuracy': self.training_accuracy, 'samples': len(labeled_data)}
    
    def predict(self, text):
        """Predict if text is spam"""
        if not self.model or not self.vectorizer:
            return self.rule_based_fallback(text), 0.5
        
        cleaned = self.clean_text(text)
        vectorized = self.vectorizer.transform([cleaned])
        
        prediction = self.model.predict(vectorized)[0]
        proba = self.model.predict_proba(vectorized)[0]
        
        return bool(prediction), max(proba)
    
    def rule_based_fallback(self, text):
        """Simple fallback detection when ML not trained"""
        text_lower = text.lower()
        spam_patterns = [
            'test', 'testing', 'sample', 'example', 'asdf', 'qwerty',
            'bitcoin', 'crypto', 'casino', 'lottery', 'prize', 'winner',
            'viagra', 'pharmacy', 'loan', 'cash'
        ]
        spam_count = sum(1 for p in spam_patterns if p in text_lower)
        
        if len(text) < 15:
            spam_count += 1
        
        return spam_count >= 2
    
    def save_model(self):
        """Save model to disk"""
        if self.model:
            joblib.dump(self.model, self.model_path)
            joblib.dump(self.vectorizer, self.vectorizer_path)
    
    def load_model(self):
        """Load model from disk"""
        try:
            if os.path.exists(self.model_path) and os.path.exists(self.vectorizer_path):
                self.model = joblib.load(self.model_path)
                self.vectorizer = joblib.load(self.vectorizer_path)
                self.is_trained = True
                return True
        except Exception as e:
            print(f"Error loading model: {e}")
        
        return False


# Create singleton instance
spam_ml = SpamMLModel()