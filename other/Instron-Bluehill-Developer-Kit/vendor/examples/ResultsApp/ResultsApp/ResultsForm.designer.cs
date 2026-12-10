namespace ResultsApp
{
    partial class ResultsForm
    {
        /// <summary>
        /// Required designer variable.
        /// </summary>
        private System.ComponentModel.IContainer components = null;

        #region Windows Form Designer generated code

        /// <summary>
        /// Required method for Designer support - do not modify
        /// the contents of this method with the code editor.
        /// </summary>
        private void InitializeComponent()
        {
            this.btnUpdateTables = new System.Windows.Forms.Button();
            this.SSTab1 = new System.Windows.Forms.TabControl();
            this.pageTable1 = new System.Windows.Forms.TabPage();
            this.gridView1 = new System.Windows.Forms.DataGridView();
            this.pageTable2 = new System.Windows.Forms.TabPage();
            this.gridView2 = new System.Windows.Forms.DataGridView();
            this.btnClose = new System.Windows.Forms.Button();
            this.SSTab1.SuspendLayout();
            this.pageTable1.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.gridView1)).BeginInit();
            this.pageTable2.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.gridView2)).BeginInit();
            this.SuspendLayout();
            // 
            // btnUpdateTables
            // 
            this.btnUpdateTables.Location = new System.Drawing.Point(222, 22);
            this.btnUpdateTables.Name = "btnUpdateTables";
            this.btnUpdateTables.Size = new System.Drawing.Size(240, 38);
            this.btnUpdateTables.TabIndex = 2;
            this.btnUpdateTables.Text = "Update Tables";
            this.btnUpdateTables.UseVisualStyleBackColor = true;
            this.btnUpdateTables.Click += new System.EventHandler(this.btnUpdateTables_Click);
            // 
            // SSTab1
            // 
            this.SSTab1.Controls.Add(this.pageTable1);
            this.SSTab1.Controls.Add(this.pageTable2);
            this.SSTab1.Location = new System.Drawing.Point(33, 66);
            this.SSTab1.Name = "SSTab1";
            this.SSTab1.SelectedIndex = 0;
            this.SSTab1.Size = new System.Drawing.Size(611, 330);
            this.SSTab1.TabIndex = 3;
            // 
            // pageTable1
            // 
            this.pageTable1.Controls.Add(this.gridView1);
            this.pageTable1.Location = new System.Drawing.Point(4, 22);
            this.pageTable1.Name = "pageTable1";
            this.pageTable1.Padding = new System.Windows.Forms.Padding(3);
            this.pageTable1.Size = new System.Drawing.Size(603, 304);
            this.pageTable1.TabIndex = 0;
            this.pageTable1.Text = "Table 1";
            this.pageTable1.UseVisualStyleBackColor = true;
            // 
            // gridView1
            // 
            this.gridView1.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.gridView1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.gridView1.Location = new System.Drawing.Point(3, 3);
            this.gridView1.Name = "gridView1";
            this.gridView1.Size = new System.Drawing.Size(597, 298);
            this.gridView1.TabIndex = 0;
            // 
            // pageTable2
            // 
            this.pageTable2.Controls.Add(this.gridView2);
            this.pageTable2.Location = new System.Drawing.Point(4, 22);
            this.pageTable2.Name = "pageTable2";
            this.pageTable2.Padding = new System.Windows.Forms.Padding(3);
            this.pageTable2.Size = new System.Drawing.Size(603, 304);
            this.pageTable2.TabIndex = 1;
            this.pageTable2.Text = "Table 2";
            this.pageTable2.UseVisualStyleBackColor = true;
            // 
            // gridView2
            // 
            this.gridView2.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.gridView2.Dock = System.Windows.Forms.DockStyle.Fill;
            this.gridView2.Location = new System.Drawing.Point(3, 3);
            this.gridView2.Name = "gridView2";
            this.gridView2.Size = new System.Drawing.Size(597, 298);
            this.gridView2.TabIndex = 0;
            // 
            // btnClose
            // 
            this.btnClose.Location = new System.Drawing.Point(315, 412);
            this.btnClose.Name = "btnClose";
            this.btnClose.Size = new System.Drawing.Size(75, 29);
            this.btnClose.TabIndex = 4;
            this.btnClose.Text = "Close";
            this.btnClose.UseVisualStyleBackColor = true;
            this.btnClose.Click += new System.EventHandler(this.btnClose_Click);
            // 
            // ResultsForm
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(6F, 13F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Font;
            this.ClientSize = new System.Drawing.Size(694, 464);
            this.Controls.Add(this.btnClose);
            this.Controls.Add(this.SSTab1);
            this.Controls.Add(this.btnUpdateTables);
            this.Name = "ResultsForm";
            this.Text = "Results Example";
            this.SSTab1.ResumeLayout(false);
            this.pageTable1.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.gridView1)).EndInit();
            this.pageTable2.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.gridView2)).EndInit();
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Button btnUpdateTables;
        private System.Windows.Forms.TabControl SSTab1;
        private System.Windows.Forms.TabPage pageTable1;
        private System.Windows.Forms.TabPage pageTable2;
        private System.Windows.Forms.DataGridView gridView1;
        private System.Windows.Forms.DataGridView gridView2;
        private System.Windows.Forms.Button btnClose;
    }
}