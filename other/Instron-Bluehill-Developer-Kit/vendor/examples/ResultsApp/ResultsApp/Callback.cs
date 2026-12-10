using Instron.Bluehill.API.BluehillAPI.Enums;
using Instron.Bluehill.API.BluehillAPI.Interfaces;
using System;
using System.ServiceModel;

namespace ResultsApp
{
    [CallbackBehavior(UseSynchronizationContext = false)]
    public class Callback : ICallback
    {
        #region Member Declaration

        /// <summary>
        /// These Events are for the client to connect to
        /// they are the middle man between the Bluehill Interface and the Client
        /// </summary>
        public event EventHandler UserClosedBluehill;
        public event EventHandler<EnumBluehillState> BHStateChanged;

        #endregion

        #region Public Property

        /// <summary>
        /// Keep a reference to the current BH state
        /// </summary>
        public EnumBluehillState CurrentBluehillState { get; set; }

        #endregion

        /// <summary>
        /// Callback that the current state changed
        /// </summary>
        /// <param name="state"></param>
        public void OnStateChanged(EnumBluehillState state)
        {
            //It is important that we use BeginInvoke here.  This will then fire this event asynchronously, allowing the initial process
            //from BHU to be completed and this allows the client to make calls back into the API from this event without getting deadlocked.
            BHStateChanged?.BeginInvoke(this, state, null, null);
            CurrentBluehillState = state;
        }

        /// <summary>
        /// Callback from BH that it is closing
        /// </summary>
        public void OnBluehillClosing()
        {
            //If the user closes BH, we need to clean up the channels.
            //Use BeginInvoke for the same reasons above
            UserClosedBluehill?.BeginInvoke(this, null, null, null);
        }

        /// <summary>
        /// Allows for automatic responses to BH dialogs
        /// Ignoring them makes them appear to the user
        /// </summary>
        /// <param name="messageID"></param>
        /// <param name="prompt"></param>
        /// <param name="defaultResponse"></param>
        /// <returns></returns>
        public EnumMessageDiagResult OnBluehillDialog(EnumMessageID messageID, string prompt, EnumMessageDiagResult defaultResponse)
        {
            //For a fully automated system you would want to handle all of the Message ID's in a specific manner
            //For other programs, the user may want to answer the message boxes themselve and the returned result should be IGNORE
            //Bluehill also sends over a default response that can be returned also but it may not be the desired response for
            //every user

            EnumMessageDiagResult dialogResult;

            switch (messageID)
            {
                //Dialogs to respond OK to
                case EnumMessageID.FileDoesNotExist:
                    {
                        dialogResult = EnumMessageDiagResult.Ok;
                        break;
                    }

                //Dialogs to respond No to
                case EnumMessageID.NewSampleWithCurrentMethod:
                case EnumMessageID.SaveTestParametersToMethod:
                case EnumMessageID.SaveSample:
                case EnumMessageID.SaveReportTemplate:
                case EnumMessageID.ErrorOpeningReferencedReportTemplate:
                    {
                        dialogResult = EnumMessageDiagResult.No;
                        break;
                    }
                //Default response
                default:
                    {
                        dialogResult = EnumMessageDiagResult.None;
                        break;
                    }
            }
            return dialogResult;
        }

        /// <summary>
        /// Used to respond and close out the event log
        /// </summary>
        /// <param name="statusCode"></param>
        /// <param name="statusMessage"></param>
        /// <returns></returns>
        public bool OnStatusLogEvent(int statusCode, string statusMessage)
        {
            return true;
        }
    }
}
