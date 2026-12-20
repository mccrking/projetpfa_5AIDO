import unittest
from build_training_dataset import encode_labels,LABELS,norm,hash_text,proposed_split

class LabelSemanticsTests(unittest.TestCase):
    def test_anxiety_is_not_silently_relabelled_as_fear(self):
        values,_,_=encode_labels('senwave_ten',{'Anxious':1,'Sad':0,'Annoyed':1})
        self.assertEqual(dict(zip(LABELS,values)),{'joy':-1,'sadness':0,'anger':-1,'fear':-1,'surprise':-1,'disgust':-1})

    def test_broad_disgust_lassitude_is_not_strict_disgust(self):
        values,_,_=encode_labels('gremo_patient_eight',{'emotionality':'Oui','categories':['Dégoût / Lassitude','Peur']})
        self.assertEqual(values[LABELS.index('disgust')],-1)
        self.assertEqual(values[LABELS.index('fear')],1)

    def test_missing_annotation_does_not_become_negative(self):
        raw={e:0 for e in LABELS};raw['disgust']=None;raw['joy']=1
        values,task,_=encode_labels('brighter_partial_six',raw)
        self.assertEqual(values[LABELS.index('disgust')],-1)
        self.assertEqual(task,'partial_multilabel')

    def test_dominant_emotion_does_not_invent_exhaustive_negatives(self):
        values,task,label=encode_labels('french_narratives_four_dominant','Peur')
        self.assertEqual(label,'fear');self.assertEqual(task,'dominant_emotion')
        self.assertEqual(sum(x==1 for x in values),1)
        self.assertEqual(sum(x==-1 for x in values),5)

    def test_goemotions_uses_published_ekman_groups(self):
        values,_,_=encode_labels('goemotions_27_plus_neutral',['anger','annoyance'])
        self.assertEqual(values,[0,0,1,0,0,0])
        mapped,_,_=encode_labels('goemotions_27_plus_neutral',['amusement','nervousness','annoyance'])
        self.assertEqual(mapped,[1,0,1,1,0,0])

    def test_non_emotional_gremo_has_explicit_negatives(self):
        values,_,_=encode_labels('gremo_patient_eight',{'emotionality':'Non','categories':[]})
        self.assertEqual(values,[0]*6)

    def test_automatic_neutral_and_secondary_emotion_is_not_all_negative(self):
        values,_,_=encode_labels('french_reviews_llm',{'emotion':'neutre','secondary_emotion':'joie'})
        self.assertEqual(values[0],1)
        self.assertEqual(values[1:],[-1]*5)

    def test_normalized_equivalents_have_same_hash(self):
        self.assertEqual(hash_text('  HELLO\nworld  '),hash_text('hello world'))

    def test_source_holdouts_are_explicit(self):
        self.assertEqual(proposed_split({'source':'GREMO-LING'}),'test')
        self.assertEqual(proposed_split({'source':'SemEval2018 Arabic','original_split':'validation'}),'test')

if __name__=='__main__':unittest.main()
