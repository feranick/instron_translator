Namespace BluehillToExcel

    Partial Public Class ToExcel
        ''' <summary>
        ''' Required designer variable.
        ''' </summary>
        Private components As System.ComponentModel.IContainer = Nothing


#Region "Windows Form Designer generated code"

        ''' <summary>
        ''' Required method for Designer support - do not modify
        ''' the contents of this method with the code editor.
        ''' </summary>
        Private Sub InitializeComponent()
            Me.btnClose = New System.Windows.Forms.Button()
            Me.SuspendLayout()
            '
            'btnClose
            '
            Me.btnClose.Location = New System.Drawing.Point(78, 22)
            Me.btnClose.Name = "btnClose"
            Me.btnClose.Size = New System.Drawing.Size(75, 29)
            Me.btnClose.TabIndex = 4
            Me.btnClose.Text = "Close"
            Me.btnClose.UseVisualStyleBackColor = True
            '
            'ToExcel
            '
            Me.AutoScaleDimensions = New System.Drawing.SizeF(6.0!, 13.0!)
            Me.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Font
            Me.ClientSize = New System.Drawing.Size(244, 72)
            Me.Controls.Add(Me.btnClose)
            Me.Name = "ToExcel"
            Me.ShowIcon = False
            Me.Text = "Export results to Excel"
            Me.ResumeLayout(False)

        End Sub

#End Region

        Private WithEvents btnClose As System.Windows.Forms.Button
    End Class
End Namespace