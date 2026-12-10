Imports System.ServiceModel
Imports Instron.Bluehill.API.BluehillAPI.Enums
Imports Instron.Bluehill.API.BluehillAPI.Interfaces

Namespace BluehillToExcel

    <CallbackBehavior(UseSynchronizationContext:=False)>
    Public Class APIClientHelper
        Implements ICallback

#Region "Events"

        'These are Standard Events and are used to notify the Client of notifications from Bluehill

        ''' <summary>
        ''' Notifies when the User has closed Bluehill
        ''' </summary>
        Public Event UserClosedBluehill()

        ''' <summary>
        ''' Notifies the Subscribers that The BH state has changed
        ''' </summary>
        Public Event BHStateChanged(ByVal state As EnumBluehillState)

        ''' <summary>
        ''' Delegate to run the state change event
        ''' </summary>
        Public Delegate Sub AsyncStateChangeDelegate(state As EnumBluehillState)

        ''' <summary>
        ''' Delegate to run the state change event
        ''' </summary>
        Public Delegate Sub AsyncCloseDelegate()

#End Region

#Region "Member Declaration"
        ''' <summary>
        ''' Current/Last Bluehill State
        ''' </summary>
        Private _currentBluehillState As EnumBluehillState

#End Region

#Region "Public Property"


        ''' <summary>
        ''' Returns the current or last Bluehill State
        ''' </summary>
        ''' <returns></returns>
        Public Property CurrentBluehillState() As EnumBluehillState
            Get
                Return _currentBluehillState
            End Get
            Set(ByVal value As EnumBluehillState)
                _currentBluehillState = value
            End Set
        End Property

#End Region

#Region "Implementation of ICallback"

        ''' <summary>
        ''' When the status changes, handle the event
        ''' It's important to call the asynch delegate to allow the BHU thread to be returned and not blocked by client event handler
        ''' </summary>
        Protected Overridable Sub OnStateChanged(state As EnumBluehillState) Implements ICallback.OnStateChanged
            CurrentBluehillState = state
            Dim worker As New AsyncStateChangeDelegate(AddressOf RaiseStateChagnedEvent)
            worker.BeginInvoke(state, Nothing, Nothing)
        End Sub

        ''' <summary>
        ''' Raises the state change event
        ''' </summary>
        ''' <param name="state"></param>
        Private Sub RaiseStateChagnedEvent(state As EnumBluehillState)
            RaiseEvent BHStateChanged(state)
        End Sub

        ''' <summary>
        ''' Implements the On Bluehill closing.
        ''' ''' It's important to call the asynch delegate to allow the BHU thread to be returned and not blocked by client event handler
        ''' </summary>
        Public Overridable Sub OnBluehillClosing() Implements ICallback.OnBluehillClosing
            Dim worker As New AsyncCloseDelegate(AddressOf RaiseCloseEvent)
            worker.BeginInvoke(Nothing, Nothing)
        End Sub

        ''' <summary>
        ''' Raises the close event
        ''' </summary>
        Private Sub RaiseCloseEvent()
            RaiseEvent UserClosedBluehill()
        End Sub

        ''' <summary>
        ''' This handles all of the Pop up messages that BH produces.  
        ''' Ignoring them makes them appear to the user
        ''' </summary>
        ''' <param name="messageID"></param>
        ''' <param name="prompt"></param>
        ''' <param name="defaultResponse"></param>
        ''' <returns></returns>
        Public Function OnBluehillDialog(ByVal messageID As EnumMessageID, ByVal prompt As String, ByVal defaultResponse As EnumMessageDiagResult) As EnumMessageDiagResult Implements ICallback.OnBluehillDialog

            'For a fully automated system you would want to handle all of the Message ID's in a specific manner
            'For other programs, the user may want to answer the message boxes themselve And the returned result should be IGNORE
            'Bluehill also sends over a default response that can be returned also but it may Not be the desired response for
            'every user
            'The messages use in the switch/case below are used as an example and can be removed or otheres can be added

            Dim ds = EnumMessageDiagResult.Ignore

            Select Case messageID
                Case EnumMessageID.FileDoesNotExist
                    ds = EnumMessageDiagResult.Ok
                'Dialogs to respond No to
                Case EnumMessageID.NewSampleWithCurrentMethod
                Case EnumMessageID.SaveTestParametersToMethod
                Case EnumMessageID.SaveSample
                Case EnumMessageID.SaveReportTemplate
                Case EnumMessageID.ErrorOpeningReferencedReportTemplate
                    ds = EnumMessageDiagResult.No

            End Select

            Return ds

        End Function

        ''' <summary>
        ''' Implements teh Status Log event Callback
        ''' The status log is the message log that exist in bluehill that contains all of the errors and warnings
        ''' In this example we do not use those messages for anything so we return true to Close the message log when it appears
        ''' </summary>
        ''' <param name="statusCode"></param>
        ''' <param name="statusMessage"></param>
        ''' <returns></returns>
        Public Function OnStatusLogEvent(ByVal statusCode As Integer, ByVal statusMessage As String) As Boolean Implements ICallback.OnStatusLogEvent
            Return True
        End Function

#End Region

    End Class
End Namespace