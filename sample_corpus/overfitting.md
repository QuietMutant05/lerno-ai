# Overfitting

## Definition
A model overfits when it learns patterns that are specific to the training data, including noise, and therefore performs worse on new data. The usual sign is a training error that keeps falling while the validation error starts to rise.

## Remedies
Common remedies are collecting more data, using a simpler model, regularisation, and early stopping. L2 regularisation adds a penalty proportional to the squared size of the weights. Dropout randomly switches off a fraction of neurons during training so the network cannot rely on any single unit. Early stopping halts training when the validation error stops improving.
