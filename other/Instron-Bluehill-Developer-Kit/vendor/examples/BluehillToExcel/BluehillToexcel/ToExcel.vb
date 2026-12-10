Imports System.IO
Imports System.Reflection
Imports Instron.Bluehill.API.BluehillAPI.Enums
Imports Instron.Bluehill.API.BluehillAPI.Helpers
Imports Instron.Bluehill.API.BluehillAPI.Interfaces
Imports Microsoft.Office.Interop.Excel

Namespace BluehillToExcel
    ''' <summary>
    ''' This API client can be run from anywhere.
    ''' This client automatically launches Bluehill when it is run.
    ''' This client connects automatically to the Bluehill API.
    ''' 
    ''' This class registers to listen to the Bluehill State changed event.
    ''' When the calculations are done the results from table 1 are exported to the predefined excel spreadsheet 
    ''' which is located at C:\Users\Public\Documents\Instron\Bluehill Universal\Output\ExcelResults.xlsx
    ''' 
    ''' If the Close button is clicked, then the Sample is closed, Bluehill is closed, and the client is closed.
    ''' If the X button is clicked, then the client disconnects from Bluehill, but Bluehill remains open.
    ''' </summary>
    Partial Public Class ToExcel
        Inherits Form

#Region "Data members"
        Friend WithEvents _apiClientHelper As APIClientHelper
        Private _apiConnectionHelper As APIConnectionHelper
        Private _bluehillAPI As IBluehillAPIService

        Private _app As Microsoft.Office.Interop.Excel.Application = Nothing
        Private _workbook As Microsoft.Office.Interop.Excel._Workbook = Nothing
        Private _worksheet As _Worksheet = Nothing
        Dim _spreadSheetFullName As String = Environment.GetFolderPath(Environment.SpecialFolder.CommonDocuments) & "\Instron\Bluehill Universal\Output\ExcelResults.xlsx"

#End Region

#Region "Constructor"
        ''' <summary>
        ''' Constructor
        ''' </summary>
        Public Sub New()
            InitializeComponent()
            SetupBluehillConnection()
        End Sub

#End Region

#Region "Event Handlers"

        ''' <summary>
        ''' Create this delegate to invoke the method to call the populate spread sheet which calls into Bluehill to get the results
        ''' This is required when ever you wish to call back into Bluehill from a Bluehill Triggered Event
        ''' </summary>
        ''' <param name="state"></param>
        Private Delegate Sub _apiClientHelper_BHStateChanged_Invoker(ByVal state As EnumBluehillState)

        ''' <summary>
        ''' Bluehill fires this event every time the  state changes
        ''' When the calculations are done we export results from table 1 to the excel spreadsheet
        ''' </summary>
        ''' <param name="state"></param>
        Private Sub _apiClientHelper_BHStateChanged(ByVal state As EnumBluehillState) Handles _apiClientHelper.BHStateChanged

            'You must use this invoke code.  If Not the process will get cross threaded.
            'Since bluehill Is the one sending the event, we can Not then call back into bluehill because it Is
            'waiting for the initial process to End.  The invoke code prevents the cross threaded issue.
            'It Is Not needed if no calls back into Bluehill are made

            'Some of the Bluehill Applications states only pertain to Prompted tests.  These will only 
            'Show up in the API when prompted test Is enabled.

            'BluehillStarting = 0,
            'BluehillHome = 1,
            'SampleOpened = 2,
            'ReadyToStartTest = 3,
            'UnableToStartTest = 4,
            'PreSample = 5, - Only Available During Prompted Test
            'PreTest = 6, - Only Available During Prompted Test
            'Testing = 7,
            'TestEnded = 8,
            'PreCalculations = 9, - Only Available During Prompted Test
            'Calculating = 10,
            'PostCalculations = 11, - Only Available During Prompted Test
            'PostSpecimen = 12, - Only Available During Prompted Test
            'PostSample = 13, - Only Available During Prompted Test
            'CrossheadReturning = 14,
            'BluehillClosing = 15

            If InvokeRequired Then
                'This is needed to prevent cross threading
                Me.Invoke(New _apiClientHelper_BHStateChanged_Invoker(AddressOf _apiClientHelper_BHStateChanged), state)
                Return
            Else
                If (state = EnumBluehillState.Calculating) Then
                    PopulateSpreadsheet()
                End If
            End If
        End Sub

        ''' <summary>
        ''' Handles the event where the user closes bluehill
        ''' </summary>
        Private Sub _apiClientHelper_UserClosedBluehill() Handles _apiClientHelper.UserClosedBluehill

            If InvokeRequired Then

                ''This type of method invoker can be used here because there are no parameters being passed
                Me.Invoke(New MethodInvoker(AddressOf _apiClientHelper_UserClosedBluehill))
                Return
            End If
            Me.Close()
        End Sub

        ''' <summary>
        ''' Close the form and release refernces
        ''' </summary>
        ''' <param name="sender"></param>
        ''' <param name="e"></param>
        Private Async Sub btnClose_Click(ByVal sender As Object, ByVal e As EventArgs) Handles btnClose.Click
            ''First make sure the sample is closed, this will allow the OnBluehillDialog handler in APIClientHelper to be hit
            ''This allows you to save your sample/method, or not.
            ''The await here will make sure we do not move forward until the close sample has been processed by BHU

            Await _bluehillAPI.CloseSample()

            ''Now it is safe to close BHU
            _bluehillAPI.CloseBluehill()

            Close()
        End Sub

#End Region

#Region "Private Functions"

        ''' <summary>
        ''' This is where we connect to bluehill
        ''' </summary>
        Private Async Sub SetupBluehillConnection()

            _apiClientHelper = New APIClientHelper()
            _apiConnectionHelper = New APIConnectionHelper()

            Dim process As Object = _apiConnectionHelper.LaunchBluehill()

            If process IsNot Nothing Then
                _bluehillAPI = Await _apiConnectionHelper.EstablishConnection(_apiClientHelper)
            End If

        End Sub

        ''' <summary>
        ''' Either starts a new instance or gets the reference to the running instance.
        ''' Then opens the file specified by _spreadSheetFullName
        ''' </summary>
        Private Sub OpenExcelDoc()
            Try
                'First try to get the refernce to running instance if any
                _app = DirectCast(System.Runtime.InteropServices.Marshal.GetActiveObject("Excel.Application"), Microsoft.Office.Interop.Excel.Application)
            Catch e1 As System.Runtime.InteropServices.COMException
                Try
                    'Otherwise start a new instance
                    _app = New Microsoft.Office.Interop.Excel.Application()

                Catch e2 As System.Runtime.InteropServices.COMException

                End Try
            End Try
        End Sub

        ''' <summary>
        ''' Here we get the results data from the results table and exports it to the Excel spreadsheet.
        ''' </summary>
        Private Async Sub PopulateSpreadsheet()

            'You can choose to get just the results or just the stats or both
            'In this example we get both.  It is received as a 2D Object array
            Dim resultsAndStats()() As Object = Await _bluehillAPI.GetResultsAndStatisticsTableData(1, EnumResultsAndStatisticsTable.ResultsAndStatistics)

            ' Find out how many results are in table 1
            Dim numColumns = resultsAndStats(1).Length

            ' Find out how many statistics are in table 1
            Dim numRows = resultsAndStats.Length

            'Get hold of the excel application
            OpenExcelDoc()

            If _app IsNot Nothing Then
                'See if the file exists
                Dim exists = File.Exists(_spreadSheetFullName)
                If (exists) Then
                    'Open the workbook
                    _workbook = _app.Workbooks.Open(_spreadSheetFullName, 0, False, 5, "", "", True, XlPlatform.xlWindows, "", True, False, 0, True, False, False)
                Else
                    'Create the file and a worksheet
                    _workbook = _app.Workbooks.Add()
                    _worksheet = CType(_workbook.Sheets("Sheet1"), Microsoft.Office.Interop.Excel._Worksheet)
                    _workbook.SaveAs(_spreadSheetFullName)
                End If

                _app.Visible = True
                If _workbook IsNot Nothing Then

                    'Rewrite the entire worksheet
                    _app.DisplayAlerts = False

                    'If the workbook has no sheets then add one
                    If _workbook.Sheets.Count = 0 Then

                        Dim oMissing As Missing = System.Reflection.Missing.Value

                        'Add a new Clean Worksheet
                        _worksheet = CType(_workbook.Worksheets.Add(oMissing), Microsoft.Office.Interop.Excel._Worksheet)
                    Else
                        'Set Sheet 1 as the sheet we write to
                        _worksheet = CType(_workbook.Sheets(1), Microsoft.Office.Interop.Excel._Worksheet)
                        _worksheet.Cells.ClearContents()
                    End If

                    _worksheet.Cells.ColumnWidth = 20
                    _worksheet.Cells.HorizontalAlignment = XlHAlign.xlHAlignCenter
                    _worksheet.Cells.WrapText = True

                    For row = 0 To (numRows - 1)
                        ' Cycle through the rows and columns to populate the excel sheet
                        For col = 0 To (numColumns - 1)
                            If resultsAndStats(row)(col) IsNot Nothing Then
                                Dim strTemp As String = resultsAndStats(row)(col).ToString()
                                _worksheet.Cells(row + 1, col + 1) = strTemp
                            End If
                        Next col
                    Next row

                    Try
                        _app.ActiveWorkbook.Save()
                    Catch e1 As Exception
                        'in case if the spreadsheet is readonly - handle errors here
                    End Try
                End If
            End If
        End Sub

#End Region

#Region "Overrides"

        ''' <summary>
        ''' Clean up any resources being used.
        ''' </summary>
        ''' <param name="disposing">true if managed resources should be disposed; otherwise, false.</param>
        Protected Overrides Sub Dispose(ByVal disposing As Boolean)

            ' Now unsubscribe from events and destroy the APIClientHelper
            If (_apiClientHelper IsNot Nothing) Then
                RemoveHandler _apiClientHelper.UserClosedBluehill, AddressOf _apiClientHelper_UserClosedBluehill
                RemoveHandler _apiClientHelper.BHStateChanged, AddressOf _apiClientHelper_BHStateChanged
                _apiClientHelper = Nothing
            End If

            If disposing AndAlso (components IsNot Nothing) Then
                components.Dispose()
            End If

            _bluehillAPI = Nothing
            _apiConnectionHelper = Nothing

            MyBase.Dispose(disposing)

        End Sub

#End Region
    End Class

End Namespace