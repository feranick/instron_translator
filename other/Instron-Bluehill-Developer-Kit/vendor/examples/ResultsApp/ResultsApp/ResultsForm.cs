using Instron.Bluehill.API.BluehillAPI.Enums;
using Instron.Bluehill.API.BluehillAPI.Helpers;
using Instron.Bluehill.API.BluehillAPI.Interfaces;
using System;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ResultsApp
{
    /// <summary>
    /// This API client can be run from anywhere.
    /// This client automatically launches Bluehill when it is run.
    /// This client connects automatically to the Bluehill API.
    /// 
    /// The Results are ready to be received when there is a Sample open in Bluehill.
    /// The Update Results button becomes active when this API client detects a Sample Open state change.
    /// 
    /// If the Close button is clicked, then the Sample is closed, Bluehill is closed, and the client is closed.
    /// If the X button is clicked, then the client disconnects from Bluehill, but Bluehill remains open.
    /// </summary>
    public partial class ResultsForm : Form
    {
        #region Member Variables

        /// <summary>
        /// Cache the APIClient Helper
        /// </summary>
        private Callback _callback;

        /// <summary>
        /// Cache the APIConnection Helper
        /// </summary>
        private APIConnectionHelper _apiConnectionHelper;

        /// <summary>
        /// Cache the BH API
        /// </summary>
        private IBluehillAPIService _bluehillAPI;

        #endregion

        #region Constructor

        /// <summary>
        /// Constructor
        /// </summary>
        public ResultsForm()
        {
            InitializeComponent();
            SetupBluehillConnection();
            btnUpdateTables.Enabled = false;
        }

        #endregion
        
        #region Event Handlers

        /// <summary>
        /// Handles CLOSE button click where we will unsubscribe, close this app but keep BHU open
        /// </summary>
        /// <param name="sender"></param>
        /// <param name="e"></param>
        private async void btnClose_Click(object sender, EventArgs e)
        {
            //First make sure the sample is closed, this will allow the OnBluehillDialog handler in APIClientHelper to be hit
            //This allows you to save your sample/method, or not.
            //The await here will make sure we do not move forward until the close sample has been processed by BHU
            await _bluehillAPI?.CloseSample();

            //Wait here until BH is settled on the homescreen, then close the form which initiates the disconnect
            await _bluehillAPI.WaitForBluehillState(EnumBluehillState.BluehillHome, 10);

            //Close the form
            this.Close();
        }

        /// <summary>
        /// When user clicks on the UpdateTables button, we get the number of tested specimens first
        /// and then call UpdateTable() as defined below.
        /// </summary>
        /// <param name="sender"></param>
        /// <param name="e"></param>
        private async void btnUpdateTables_Click(object sender, EventArgs e)
        {
            // Clean grid views before populating them
            gridView1.Rows.Clear();
            gridView2.Rows.Clear();

            try
            {
                //Make sure we are in a goot state to collect test results.
                if (_bluehillAPI != null && _callback.CurrentBluehillState == EnumBluehillState.ReadyToStartTest)
                {
                    int iSpecimens = _bluehillAPI.GetNumberOfTestedSpecimens();
                    if (iSpecimens > 0)
                    {
                        await UpdateTable(1, gridView1);
                        await UpdateTable(2, gridView2);
                    }
                }
            }
            catch (Exception ex)
            {
                const string msgCaption = "Exception thrown";
                string msgText = ex.Message;

                MessageBox.Show(msgText, msgCaption, MessageBoxButtons.OK);
            }
        }

        /// <summary>
        /// Bluehill fires this event every time the application state changes
        /// We enable the UpdateTables button only when a sample is open
        /// </summary>
        /// <param name="sender"></param>
        /// <param name="applicationState"></param>
        private void Callback_BhStateChanged(object sender, EnumBluehillState applicationState)
        {
            //Get back on the main thread for UI work
            if (InvokeRequired)
            {
                //This is needed to prevent cross threading
                Invoke(new MethodInvoker(delegate { Callback_BhStateChanged(this, applicationState); }));
                return;
            }

            /*
                Some of the Bluehill Applications states only pertain to Prompted tests.  These will only 
                Show up in the API when prompted test is enabled.

                    BluehillStarting = 0,
                    BluehillHome = 1,
                    SampleOpened = 2,
                    ReadyToStartTest = 3,
                    UnableToStartTest = 4,
                    PreSample = 5, - Only Available During Prompted Test
                    PreTest = 6, - Only Available During Prompted Test
                    Testing = 7,
                    TestEnded = 8,
                    PreCalculations = 9, - Only Available During Prompted Test
                    Calculating = 10,
                    PostCalculations = 11, - Only Available During Prompted Test
                    PostSpecimen = 12, - Only Available During Prompted Test
                    PostSample = 13, - Only Available During Prompted Test
                    CrossheadReturning = 14,
                    BluehillClosing = 15
            */
            switch (applicationState)
            {
                case EnumBluehillState.BluehillHome:      //System idle - Method and Sample are closed
                    {
                        gridView1.Visible = false;
                        gridView2.Visible = false;
                        gridView1.ClearSelection();
                        gridView2.ClearSelection();
                        btnUpdateTables.Enabled = false;
                    }
                    break;

                case EnumBluehillState.SampleOpened:    //When a sample is opened, we can now access the results data from it
                    {
                        gridView1.Visible = true;
                        gridView2.Visible = true;
                        btnUpdateTables.Enabled = true;
                    }
                    break;

                case EnumBluehillState.ReadyToStartTest:    //On a live system or when in demo mode, this will fill the tables after a specimen has tested.
                    {
                        btnUpdateTables_Click(this, null);
                    }
                    break;
            }
        }

        /// <summary>
        /// Handles when the user closes bluehill
        /// </summary>
        /// <param name="sender"></param>
        /// <param name="e"></param>
        private void Callback_UserClosedBluehill(object sender, EventArgs e)
        {
            if (InvokeRequired)
            {
                //This is needed to prevent cross threading
                Invoke(new MethodInvoker(delegate { Callback_UserClosedBluehill(sender, e); }));
                return;
            }            
            this.Close();
        }

        #endregion

        #region Private Methods

        /// <summary>
        /// Sets up the BH API and launches BHU
        /// </summary>
        private async void SetupBluehillConnection()
        {
            //Now have the API Client helper connect to BHU
            _callback = new Callback();
            _callback.BHStateChanged += Callback_BhStateChanged;
            _callback.UserClosedBluehill += Callback_UserClosedBluehill;

            //Create the connection and launch BHU
            _apiConnectionHelper = new APIConnectionHelper();
            var process = _apiConnectionHelper.LaunchBluehill();

            if (process != null)
            {
                // Establish the API Connection with our ICallback
                _bluehillAPI = await _apiConnectionHelper.EstablishConnection(_callback);
            }
        }

        /// <summary>
        /// First initialize the grid - Set the column and statistic headings, mark excluded specimens
        /// Then get the results and statistic values and put them on the grid.
        /// </summary>
        /// <param name="tableNum">Table1 or Table2 - request Bluehill data from the specified table</param>
        /// <param name="grid">Grid control to display data</param>
        private async Task UpdateTable(int tableNum, DataGridView grid)
        {
            //Gets the Results and Stats.
            var results = await _bluehillAPI.GetResultsAndStatisticsTableData(tableNum, EnumResultsAndStatisticsTable.ResultsAndStatistics);

            //Results get returned by rows
            //Index 0 is the column headers, so [0][0] is null, [0][1] is the first result name
            //The specimen number is always in the first column [0][x]
            //Index 1 is the first specimen
            if (results[0].Length > 1)
            {
                grid.ColumnCount = results[0].Length;
                grid.RowCount = results.Length;

                int curRow = 0;
                int curCol = 0;

                foreach (object[] resultRow in results)
                {
                    grid.Columns[curCol].HeaderCell.Style.WrapMode = DataGridViewTriState.True;

                    foreach (object cellData in resultRow)
                    {
                        grid[curCol, curRow].Value = (string)cellData;
                        grid[curCol, curRow].Style.Alignment = DataGridViewContentAlignment.MiddleCenter;
                        grid[curCol, curRow].Style.WrapMode = DataGridViewTriState.True;

                        curCol++;
                    }
                    curRow++;

                    curCol = 0; //Reset to 1st col
                }
                grid.AutoResizeColumns();
            }
        }

        #endregion

        #region Overrides

        /// <summary>
        /// Clean up any resources being used.
        /// Gets called when this.Close() is called
        /// </summary>
        /// <param name="disposing">true if managed resources should be disposed; otherwise, false.</param>
        protected override void Dispose(bool disposing)
        {
            //Now unsubscribe from events and remove the APIClientHelper reference
            if (_callback != null)
            {
                _callback.UserClosedBluehill -= Callback_UserClosedBluehill;
                _callback.BHStateChanged -= Callback_BhStateChanged;
                _callback = null;
            }

            _bluehillAPI = null;

            //Dispose of the connection helper to close the connection to the BH API
            _apiConnectionHelper?.Dispose();
            _apiConnectionHelper = null;

            if (disposing)
            {
                components?.Dispose();
            }

            base.Dispose(disposing);
        }

        #endregion
    }
}

