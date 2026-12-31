# Deep Learning Studio • Phase 10

## First training run

1. Import a dataset such as Iris. Open **Deep Learning** in the dataset sidebar or **AutoML Studio → Deep Learning Studio**. Choose an original version and target. Check the suggested task and exclude identifiers, outcome proxies and unavailable future observations.
2. Select input features and automatic preprocessing or a compatible saved Phase 6 recipe. For univariate forecasting, choose a complete numeric outcome, unique time column and regularly spaced observations.
3. Select a layer under the diagram to edit its width, activation, dropout or normalization. Add, remove or move layers using the controls. The diagram draws up to five representative nodes per column. The actual widths appear in the labels. Preprocessing determines the input width independently in each fold.
4. Choose optimizer, learning rate, batch size, epochs, weight decay, patience, scheduler, inner validation percentage and device. For a quick CPU check use 4 epochs, 2 outer folds and the default batch size. Optionally check a classical model to fit alongside the network.
5. Set the comparison metric, seed, outer fold count, test percentage and total seconds. **Train network** starts the local worker. The epoch counter restarts for each fold and then for the development fit. Graphs show loss, learning rate and classification accuracy. A best-epoch marker identifies which weights are kept. Cancel stops the worker.
6. After completion, open **View leaderboard** and compare the validation scores. **Select** saves a final model choice within that job. Use **Training history** to reopen the configuration and curves. Checkpoints are saved automatically. No export or model upload is required.

## Architecture

|Problem|Hidden blocks|Output and loss|
|---|---|---|
|Binary classification|Feedforward ANN with one hidden layer or MLP with multiple layers|Single sigmoid probability with binary cross-entropy or two softmax probabilities with cross-entropy|
|Multiclass classification|ANN or MLP|One logit per training class with cross-entropy and softmax probabilities|
|Regression|ANN or MLP|Linear scalar with MSE, MAE or Huber loss|
|Forecasting|Stacked LSTM with configurable lookback|Last hidden step to a linear scalar with MSE, MAE or Huber loss|

The training loss consumes logits directly for classification. The model applies sigmoid or softmax when producing probabilities. Each block applies its linear or recurrent transformation, optional batch normalization, activation and dropout. ReLU, LeakyReLU, Sigmoid, Tanh and GELU are available. LSTM activations apply to recurrent outputs. PyTorch retains standard internal gates. A final batch of one is combined with its predecessor to support batch normalization.

Adam, AdamW, SGD and RMSprop use the configured learning rate and weight decay. Constant, step, cosine and validation-plateau schedules are available. The plateau schedule halves the rate after a shorter plateau than early stopping. Gradient norm is clipped at 5. The seed controls splits, initial parameters and batch permutations. Hardware and library versions can affect exact reproducibility.

## Evaluation and time boundaries

The same development partition and outer folds serve the network, baseline and optional classical candidates. The worker holds back 10–40% of rows using Phase 8 split rules. Only development rows enter the comparison. Each neural fit reserves an additional 10–40% of its own training partition for early stopping. The split preserves groups or duplicate vectors and stratifies independent classification data. Phase 6 learns input transforms on the remaining training rows. Training-only resampling and class weights are supported. Class labels are encoded using training classes. Numeric outcomes are standardized with training statistics and returned to the original units for scoring.

Forecasting sorts rows before splitting. Both outer and inner validation windows follow training in time. Training windows end immediately before their labels. Inner validation starts with the training tail and rolls forward using predictions only. Outer validation starts with the full preceding observed history, including the completed early-stopping interval. The scaler and weights have never fitted those validation targets. Forecasts are recursive and univariate, with no future features or interpolation.

Each fit restores the weights with the lowest inner validation loss. The UI shows the current fit's trace and retains the development trace after completion. Fold summaries appear under hyperparameters. The baseline and classical candidates use all outer training rows. A network uses a subset for gradient updates because it reserves the early-stopping interval. Rank by the mean outer scores, never the inner loss or test data. Comparison is limited to the same run. Neural jobs do not use Phase 9 hyperparameter searches.

## Storage and limits

- The private job directory contains **best.pt** with the development fit's best CPU state dictionary and plain architecture metadata, plus **preprocessing.joblib** with fitted transformations, input order, label encoder, recipe, plan and split positions. Keep both files together. The internal checkpoint reader uses PyTorch weights-only loading. Never load untrusted Joblib files. Training history records the plan, current epoch trace and validation report in PostgreSQL.
- Use 1–8 layers of 1–512 units, dropout 0–0.9, 1–200 epochs, batches of 2–512 and lookback 2–128. LSTM total width is limited to 768, with batch × lookback × total width at most 4 million. Short series may require smaller windows or fewer folds. Check class support in every training subset.
- The locked environment installs CPU PyTorch from the official CPU index. CPU is the default. Auto checks CUDA availability in the worker and uses CUDA when a compatible runtime and device are available. The locked CPU build cannot use CUDA. The worker's existing memory, CPU, output and wall-clock limits apply. Only one local job runs at once. Cancellation and timeouts do not create resumable optimizer states.
