
import pandas as pd

df = pd.read_csv(
    r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc\species_taxonomy.csv"
)

print("Colonnes disponibles :")
print(df.columns.tolist())

print("\nAperçu :")
print(df.head())

# Vérifier la répartition des taxons
colonne = "class"  # À adapter selon les colonnes disponibles

if colonne in df.columns:
    print("\nRépartition par classe :")
    print(df[colonne].value_counts(dropna=False))
else:
    print(f"\nLa colonne '{colonne}' n'existe pas.")
